"""Adapter: local HTTP server for the browser UI. Listens on 127.0.0.1 only."""

from __future__ import annotations

import hashlib
import json
import logging
import threading
import sqlite3
import time
import uuid
from datetime import datetime, timedelta, timezone
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from collections.abc import Callable
from typing import Any
from urllib.parse import parse_qs, quote, urlsplit

import copy as _copy

from backend import bale_client, bale_store, clock, dashboard_rules, draft_rules, excel_io, excel_rules, form_profile_rules, form_profile_store, group_store, help_docx, help_rules, help_store, history_store, messages, network_messages, openapi_rules, postman_import, profile_backup, profile_store, response_xlsx, rest_batch_service, rest_client, rest_job_state, rest_rules, schedule_store, scheduler, schema_diff, service_store, settings, soap_rules, test_runner, transfer_rules, user_profile, workspace, wsdl_rules
from backend.profile_rules import attach_method, flat_to_bundle, is_bundle, locate_method, normalize_endpoint, runtime_id
from backend import soap_client
from backend import app_update
from backend.batch_service import run_batch
from backend.job_state import RUNNING, BusyError, JobSnapshot, JobState, NotLoadedError
from backend.models import BatchOptions, InputRow, RowResult, TransportError
from backend.profile_rules import Auth, Column, ProfileError, ServiceProfile, bulk_profile
from backend.soap_client import SoapClient

logger = logging.getLogger(__name__)
_update_lock = threading.Lock()

_CONTENT_TYPES = {
    ".html": "text/html; charset=utf-8",
    ".js": "application/javascript; charset=utf-8",
    ".css": "text/css; charset=utf-8",
    ".woff2": "font/woff2",
    ".png": "image/png",
    ".svg": "image/svg+xml",
}
_XLSX_TYPE = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
_DOCX_TYPE = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


class ApiError(Exception):
    def __init__(self, status: HTTPStatus, code: str, field: str = "", **params: str) -> None:
        super().__init__(code)
        self.status = status
        self.message = messages.text(code, **params)
        self.field = field  # the form field at fault, so the page can mark it


_DISCOVERY_CACHE_SECONDS = 300  # how long a WSDL read is reused for a saved method opened from the sidebar


class BatchHTTPServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        job: JobState,
        ui_dir: Path,
        registry: profile_store.Registry,
        services: service_store.ServiceStore,
        groups: group_store.GroupStore,
        helps: help_store.HelpStore,
        history: history_store.HistoryStore,
        schedules: schedule_store.ScheduleStore,
        bale: bale_store.BaleStore,
        port: int = 0,
        form_profiles: form_profile_store.FormProfileStore | None = None,
        workspace_manager: workspace.WorkspaceManager | None = None,
    ) -> None:
        super().__init__((settings.SERVER_HOST, port), _Handler)
        self.instance = uuid.uuid4().hex  # changes on every restart; the page uses it to know the new server is up
        self.restart_requested = False
        self.job = job
        self.rest_job = rest_job_state.RestJobState()
        self.ui_dir = ui_dir
        self.registry = registry
        self.services = services
        self.groups = groups
        self.helps = helps
        self.history = history
        self.schedules = schedules
        self.bale = bale
        self.form_profiles = form_profiles or form_profile_store.FormProfileStore(settings.data_root() / "form_profiles.json")
        self.workspace = workspace_manager  # None: the stores keep the paths they were given (tests)
        self.tests = test_runner.TestRunner(history, rest_caller=lambda job: _rest_job_result(self, job))
        self.scheduler = scheduler.Scheduler(
            schedules,
            self.tests,
            bale,
            history,
            build_job=lambda endpoint, operation: _build_any_test_job(endpoint, operation, self.profiles, self.services),
            is_read_only=services.is_read_only,
        )
        self.discovered: dict[str, wsdl_rules.DiscoveredService] = {}
        self.discovered_at: dict[str, float] = {}  # monotonic time of the last read of each WSDL
        self.method_names: dict[tuple[str, str], str] = {}  # display names for methods without a profile yet

    @property
    def profiles(self) -> dict[str, ServiceProfile]:
        """Runtime methods by id. Kept as a property so the handlers read the same registry the store updates."""
        return self.registry.profiles

    @property
    def allowed_hosts(self) -> frozenset[str]:
        """Only the local origin is accepted, which blocks DNS-rebinding attacks against this port."""
        port = self.server_address[1]
        return frozenset({f"127.0.0.1:{port}", f"localhost:{port}"})


class _Handler(BaseHTTPRequestHandler):
    server: BatchHTTPServer  # narrowed for type checkers
    server_version = "API Lab"  # HTTP headers are Latin-1 only, so the Latin name goes here
    sys_version = ""

    def do_GET(self) -> None:
        self._handle("GET")

    def do_POST(self) -> None:
        self._handle("POST")

    def log_message(self, format: str, *args: Any) -> None:
        logger.debug("http: %s", format % args)

    def _handle(self, method: str) -> None:
        try:
            if self.headers.get("Host", "") not in self.server.allowed_hosts:
                raise ApiError(HTTPStatus.FORBIDDEN, "invalid_host")
            path = urlsplit(self.path).path
            route = _ROUTES.get((method, path))
            if route is not None:
                route(self)
                return
            if method == "GET" and path.startswith("/static/"):
                self._static(path[len("/static/"):])
                return
            raise ApiError(HTTPStatus.NOT_FOUND, "not_found")
        except ApiError as error:
            body = {"error": error.message}
            if error.field:
                body["field"] = error.field
            self._json(body, error.status)
        except Exception:
            logger.exception("request failed")
            self._json({"error": messages.text("unexpected_error")}, HTTPStatus.INTERNAL_SERVER_ERROR)

    # ----- routes -----

    def _index(self) -> None:
        self._static("index.html")

    def _static(self, name: str) -> None:
        if name not in settings.UI_FILES:
            raise ApiError(HTTPStatus.NOT_FOUND, "not_found")
        path = self.server.ui_dir / name
        self._send(HTTPStatus.OK, path.read_bytes(), _CONTENT_TYPES[path.suffix])

    def _profiles(self) -> None:
        bundles = sorted(
            (_bundle_summary(bundle, self.server.registry) for bundle in self.server.registry.bundles.values()),
            key=lambda item: item["title"],
        )
        self._json({"bundles": bundles})

    def _save_profile(self) -> None:
        document = self._read_json()
        try:
            bundle = document if is_bundle(document) else flat_to_bundle(document)
            self.server.registry.put(bundle, save=True)
        except ProfileError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "profile_invalid", detail=str(error)) from error
        self._json(_bundle_summary(bundle, self.server.registry))

    def _upload(self) -> None:
        profile = bulk_profile(self._profile_from_query())  # an Excel run takes every parameter from the file
        if not profile.columns:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_columns_for_bulk")
        data = self._read_body(settings.MAX_UPLOAD_BYTES, "no_file")
        try:
            header, numbered = excel_io.read_sheet(data)
        except Exception as error:
            # Log the exception type only; the file content is never logged.
            logger.warning("excel read failed: %s", type(error).__name__)
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_excel") from error
        try:
            rows = excel_rules.parse_rows(header, numbered, profile.columns)
        except excel_rules.MissingColumnError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "missing_column", column=error.column) from error
        try:
            self.server.job.load(rows, profile)
        except BusyError as error:
            raise ApiError(HTTPStatus.CONFLICT, "busy") from error
        self._json(_preview_view(rows, profile))

    def _start(self) -> None:
        job = self.server.job
        profile = job.loaded_profile()
        if profile is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "not_loaded")
        if not any(row.problem is None for row in job.loaded_rows()):
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_valid_rows")
        payload = self._read_json()
        client, options = _prepare_run(payload, profile)
        valid_rows = [row for row in job.loaded_rows() if row.problem is None]
        self._launch(client, options, _call_record(payload, profile, "bulk", rows=valid_rows))

    def _manual(self) -> None:
        payload = self._read_json()
        profile = self._profile_by_id(_string(payload, "profile"))
        raw_values = payload.get("values")
        if not isinstance(raw_values, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")
        row = excel_rules.row_from_values(1, raw_values, profile.columns)
        if row.problem is not None:
            note = messages.result_note(row.problem, row.problem_column, "")
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_row", field=row.problem_column or "", detail=note)
        client, options = _prepare_run(payload, profile)  # validate settings before touching the job
        try:
            self.server.job.load([row], profile)
        except BusyError as error:
            raise ApiError(HTTPStatus.CONFLICT, "busy") from error
        self._launch(client, options, _call_record(payload, profile, "manual", values=raw_values))

    def _status(self) -> None:
        self._json({**_status_view(self.server.job.snapshot()), "instance": self.server.instance,
                    "app_version": settings.APP_VERSION})

    def _restart(self) -> None:
        self.server.restart_requested = True
        self.server.job.request_stop()
        self._json({"restarting": True})
        # Shut down from another thread: serve_forever() runs on the main thread and must return.
        threading.Thread(target=self.server.shutdown, name="restart", daemon=True).start()

    def _app_update_check(self) -> None:
        try:
            release = app_update.latest_release()
        except Exception:
            logger.exception("release check failed")
            self._json({"error": "دریافت اطلاعات نسخه از GitHub ممکن نشد."}, HTTPStatus.BAD_GATEWAY)
            return
        self._json({key: release[key] for key in (
            "current", "latest", "available", "install_supported", "package_ready", "digest")})

    def _app_update_install(self) -> None:
        origin = f"http://{self.headers.get('Host', '')}"
        if self.headers.get("Origin") != origin or self.headers.get_content_type() != "application/json":
            raise ApiError(HTTPStatus.FORBIDDEN, "invalid_host")
        payload = self._read_json()
        if not _update_lock.acquire(blocking=False):
            self._json({"error": "به‌روزرسانی در حال انجام است."}, HTTPStatus.CONFLICT)
            return
        scheduled = False
        self.server.update_progress = 0
        try:
            release = app_update.latest_release()
            if not release["available"]:
                self._json({"installing": False, "current": release["current"]})
                return
            if (payload.get("version"), payload.get("digest")) != (release["latest"], release["digest"]):
                raise ValueError("نسخهٔ انتشار تغییر کرده است؛ دوباره به‌روزرسانی را بررسی کنید.")
            app_update.stage_install(release, self.server.server_address[1],
                                     lambda percent: setattr(self.server, "update_progress", percent))
            self.server.update_progress = 95
            scheduled = True
            self._json({"installing": True})
        except ValueError as error:
            self._json({"error": str(error)}, HTTPStatus.BAD_REQUEST)
        except Exception:
            logger.exception("update staging failed")
            if not scheduled:
                self._json({"error": "دریافت یا آماده‌سازی بستهٔ به‌روزرسانی ناموفق بود."}, HTTPStatus.BAD_GATEWAY)
        finally:
            if scheduled:
                self.server.job.request_stop()
                self.server.rest_job.request_stop()
                threading.Thread(target=self.server.shutdown, name="app-update", daemon=True).start()
            else:
                self.server.update_progress = 0
                _update_lock.release()

    def _app_update_progress(self) -> None:
        self._json({"percent": getattr(self.server, "update_progress", 0)})

    def _response(self) -> None:
        try:
            index = int(self._query_value("index"))
        except ValueError as error:
            raise ApiError(HTTPStatus.NOT_FOUND, "response_not_found") from error
        results = self.server.job.snapshot().results
        if not 0 <= index < len(results):
            raise ApiError(HTTPStatus.NOT_FOUND, "response_not_found")
        result = results[index]
        self._json(_row_detail(index, result))

    def _rest_batch_response(self) -> None:
        try:
            index = int(self._query_value("index"))
        except ValueError as error:
            raise ApiError(HTTPStatus.NOT_FOUND, "response_not_found") from error
        results = self.server.rest_job.snapshot().results
        if not 0 <= index < len(results):
            raise ApiError(HTTPStatus.NOT_FOUND, "response_not_found")
        self._json(_row_detail(index, results[index]))

    def _stop(self) -> None:
        self.server.job.request_stop()
        self._json({"stopping": True}, HTTPStatus.ACCEPTED)

    def _download(self) -> None:
        snapshot = self.server.job.snapshot()
        if not snapshot.results or snapshot.profile is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_results")
        body = excel_io.write_soap_results(snapshot.results)
        self._send(
            HTTPStatus.OK,
            body,
            _XLSX_TYPE,
            extra_headers={"Content-Disposition": 'attachment; filename="results.xlsx"'},
        )

    def _template(self) -> None:
        profile = bulk_profile(self._profile_from_query())
        if not profile.columns:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_columns_for_bulk")
        body = excel_io.write_template([column.name for column in profile.columns])
        self._send(
            HTTPStatus.OK,
            body,
            _XLSX_TYPE,
            extra_headers={"Content-Disposition": 'attachment; filename="template.xlsx"'},
        )

    def _services(self) -> None:
        """The sidebar list. ?kind= filters the methods each service shows (soap or rest); without it, everything."""
        kind = self._query_value("kind") or None
        if kind not in (None, "soap", "rest"):
            kind = None
        self._json({"services": self.server.services.services(kind)})

    def _service_rename(self) -> None:
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        if not endpoint or not any(item["endpoint"] == endpoint for item in self.server.services.services()):
            raise ApiError(HTTPStatus.BAD_REQUEST, "discover_first")
        if not self.server.services.rename(endpoint, _string(payload, "name")):
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "invalid_settings")
        self._json(_both_service_lists(self.server))

    def _method_rename(self) -> None:
        payload = self._read_json()
        title = " ".join(str(payload.get("title", "")).split())
        if not 1 <= len(title) <= 80:
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_title_invalid")
        if not self.server.services.rename_method(_string(payload, "endpoint"), _string(payload, "operation"), title):
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        self._json(_both_service_lists(self.server))

    def _method_delete(self) -> None:
        payload = self._read_json()
        if not self.server.services.remove_method(_string(payload, "endpoint"), _string(payload, "operation")):
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        self._json(_both_service_lists(self.server))

    def _service_delete(self) -> None:
        """Removes a whole service with its saved methods (SOAP or REST). Profiles, history and help texts stay."""
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        if not self.server.services.remove_service(endpoint):
            raise ApiError(HTTPStatus.BAD_REQUEST, "service_not_found")
        self._json(_both_service_lists(self.server))

    def _method_move(self) -> None:
        """Drag and drop in the sidebar: a method takes a new place in its own service, or (REST only) in another one."""
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        operation_name = _string(payload, "operation")
        target = _string(payload, "target_endpoint") or endpoint
        try:
            index = int(payload.get("index", 0))
        except (TypeError, ValueError) as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "move_invalid") from error
        try:
            # `before` names the method the dragged one goes in front of; empty means the end of the service
            new_operation = self.server.services.move_method(
                endpoint, operation_name, target, index,
                _string(payload, "before") if "before" in payload else None,
            )
        except service_store.ServiceStoreError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code) from error
        if (target, new_operation) != (endpoint, operation_name):
            # saved references follow the method: the selected services and the scheduled tests
            for store in (self.server.groups, self.server.schedules):
                try:
                    store.move_method(endpoint, operation_name, target, new_operation)
                except OSError:
                    logger.warning("references of a moved method were not updated")
        self._json({**_both_service_lists(self.server), "operation": new_operation})

    def _services_clear(self) -> None:
        self.server.services.clear()
        self._json({"services": []})

    def _groups(self) -> None:
        self._json({"groups": self.server.groups.groups()})

    def _group_save(self) -> None:
        payload = self._read_json()
        items = payload.get("items")
        try:
            groups = self.server.groups.save(_string(payload, "id"), _string(payload, "name"), items)
        except group_store.GroupError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code) from error
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "group_not_saved") from error
        self._json({"groups": groups})

    def _help_source(self, endpoint: str, operation_name: str) -> dict[str, Any]:
        """Where the help of a method takes its inputs from, in this order: a saved profile of the same endpoint, the
        WSDL read by 'دریافت متدها', and the saved method. A help can be made from any of them; a profile is not needed."""
        key = _endpoint_key(endpoint)
        stored = self.server.helps.method_help(key, operation_name)
        profile = _saved_profile_for(endpoint, operation_name, self.server.profiles)
        if profile is not None and _endpoint_key(profile.endpoint) != key:
            profile = None
        discovered = next(
            (service for address, service in self.server.discovered.items() if _endpoint_key(address) == key), None
        )
        wsdl_operation = next((item for item in discovered.operations if item.name == operation_name), None) if discovered else None
        record = next((item for item in self.server.services.records() if _endpoint_key(item.get("endpoint")) == key), None)
        record_method = next((item for item in (record or {}).get("methods", []) if item.get("operation") == operation_name), None)
        saved_names = list(stored.get("inputs", {}).keys())

        if wsdl_operation is not None:
            # the WSDL has every input, with the fields inside objects; a value fixed in the profile is still an input
            fields = help_rules.fields_from_wsdl(wsdl_operation)
            default_code = profile.result.success_value if profile is not None else ""
            if profile is not None:
                known = {field["name"] for field in fields}
                fields += [field for field in help_rules.fields_from_profile(profile) if field["name"] not in known]
                title, source = profile.service or profile.title, "profile"
            else:
                title, source = discovered.name or endpoint, "wsdl"
            tree = wsdl_operation.output_tree or None
        elif profile is not None:
            fields, default_code = help_rules.fields_from_profile(profile), profile.result.success_value
            title, source = profile.service or profile.title, "profile"
            tree = None
        elif record_method is not None:
            values = (record_method.get("manual") or {}).get("values") or {}
            fields, default_code = help_rules.fields_from_names(list(values.keys())), ""
            title, source = (record or {}).get("name") or operation_name, "record"
            tree = None
        elif stored.get("inputs") or stored.get("outputs") or stored.get("codes") or stored.get("tree"):
            fields, default_code = [], ""
            title, source = operation_name, "saved"
            tree = None
        else:
            raise ApiError(HTTPStatus.BAD_REQUEST, "help_source_missing")

        # the response structure comes from the WSDL whenever it is known, whichever source gave the inputs
        if wsdl_operation is not None and wsdl_operation.output_tree:
            tree = wsdl_operation.output_tree
        # names the user has labelled before stay in the help even when the current source does not list them
        known = {field["name"] for field in fields}
        fields += help_rules.fields_from_names([name for name in saved_names if name not in known])
        if tree is None and stored.get("tree"):
            try:
                tree = help_rules.tree_from_dicts(stored["tree"])
            except help_rules.HelpError:
                tree = None
        # fields the WSDL does not describe are taken from the last successful response of this method
        sample = self.server.history.last_response(endpoint.strip(), operation_name)
        if sample:
            tree = help_rules.tree_with_sample(tree or (), sample) or None
        return {
            "endpoint": endpoint.strip(),
            "key": key,
            "operation": operation_name,
            "title": title,
            "source": source,
            "fields": fields,
            "default_code": default_code,
            "tree": tree,
            "stored": stored,
            "schema_notes": list(discovered.schema_notes) if discovered is not None else [],
        }

    def _help_model(self, source: dict[str, Any]) -> dict[str, Any]:
        service = self.server.helps.service_help(source["key"])
        return help_rules.build_document_from_fields(
            endpoint=source["endpoint"],
            operation=source["operation"],
            title=source["title"],
            fields=source["fields"],
            service=service,
            method=source["stored"],
            tree=source["tree"],
            default_code=source["default_code"],
        )

    def _help_get(self) -> None:
        source = self._help_source(self._query_value("endpoint"), self._query_value("operation"))
        model = self._help_model(source)
        descriptions = source["stored"].get("outputs", {})
        self._json({
            "endpoint": source["endpoint"],
            "operation": source["operation"],
            "source": source["source"],
            "service": self.server.helps.service_help(source["key"]),
            "inputs": model["inputs"],
            "outputs": [
                {**entry, "description": descriptions.get(entry["path"], "")}
                for entry in (help_rules.output_entries(source["tree"]) if source["tree"] else [])
            ],
            "codes": model["codes"],
            "tree_available": source["tree"] is not None,
            "schema_notes": source["schema_notes"],  # the imported schema files that could not be read, and why
        })

    def _help_save(self) -> None:
        payload = self._read_json()
        source = self._help_source(_string(payload, "endpoint"), _string(payload, "operation"))
        try:
            cleaned = help_rules.clean_help(payload)
        except help_rules.HelpError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "help_invalid", detail=error.detail) from error
        known_inputs = {field["name"] for field in source["fields"]}
        inputs = {name: value for name, value in cleaned["inputs"].items() if name in known_inputs}
        outputs = cleaned["outputs"]
        if source["tree"] is not None:
            known_paths = {entry["path"] for entry in help_rules.output_entries(source["tree"])}
            outputs = {path: value for path, value in outputs.items() if path in known_paths}
        try:
            self.server.helps.save(
                source["key"],
                source["operation"],
                cleaned["service"],
                {"inputs": inputs, "outputs": outputs, "codes": cleaned["codes"]},
                help_rules.tree_to_dicts(source["tree"]) if source["tree"] is not None else None,
            )
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "help_not_saved") from error
        self._json({"saved": True})

    def _help_label_save(self) -> None:
        """Saves the Persian name of one input, typed in the parameter table. Nothing else of the help changes."""
        payload = self._read_json()
        source = self._help_source(_string(payload, "endpoint"), _string(payload, "operation"))
        name = _string(payload, "name")
        if name not in {field["name"] for field in source["fields"]}:
            raise ApiError(HTTPStatus.BAD_REQUEST, "help_invalid", detail="inputs")
        try:
            label = help_rules.clean_label(payload.get("label"))
        except help_rules.HelpError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "help_invalid", detail=error.detail) from error
        try:
            self.server.helps.set_input_label(source["key"], source["operation"], name, label)
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "help_not_saved") from error
        self._json({"saved": True})

    def _help_download(self) -> None:
        source = self._help_source(self._query_value("endpoint"), self._query_value("operation"))
        body = help_docx.build_docx(self._help_model(source))
        filename = f"راهنما - {source['operation']}.docx"
        self._send(
            HTTPStatus.OK,
            body,
            _DOCX_TYPE,
            extra_headers={
                "Content-Disposition": f"attachment; filename=\"help.docx\"; filename*=UTF-8''{quote(filename)}",
            },
        )

    def _group_delete(self) -> None:
        payload = self._read_json()
        try:
            groups = self.server.groups.delete(_string(payload, "id"))
        except group_store.GroupError as error:
            raise ApiError(HTTPStatus.NOT_FOUND, error.code) from error
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "group_not_saved") from error
        self._json({"groups": groups})

    # ----- dashboard, tests, schedules and Bale -----

    def _period(self) -> tuple[str, str, datetime, datetime]:
        end = _moment(self._query_value("to")) or datetime.now(timezone.utc)
        start = _moment(self._query_value("from")) or (end - timedelta(hours=24))
        if start > end:
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")
        return start.isoformat(timespec="seconds"), end.isoformat(timespec="seconds"), start, end

    def _dashboard_stats(self) -> None:
        start_text, end_text, start, end = self._period()
        endpoint = self._query_value("endpoint") or None
        kind = self._query_value("kind") or None
        # the figures are computed by SQLite; only the failed runs are read one by one (for the error texts)
        totals = self.server.history.method_totals(start_text, end_text, endpoint, kind)
        buckets = self.server.history.buckets(start_text, end_text, endpoint, daily=(end - start) > timedelta(days=3), kind=kind)
        self._json({
            "from": start_text,
            "to": end_text,
            "methods": dashboard_rules.methods_from_totals(totals),
            "series": dashboard_rules.series_from_buckets(buckets, start, end),
            "trend": self._trend(start_text, end_text, start, end, endpoint, kind),
        })

    def _trend(self, start_text: str, end_text: str, start: datetime, end: datetime,
               endpoint: str | None, kind: str | None) -> dict[str, Any]:
        seconds = (end - start).total_seconds()
        step = 30 if seconds <= 3600 else 300 if seconds <= 6 * 3600 else 3600 if seconds <= 3 * 86400 else 86400
        first, last = int(start.timestamp()) // step, int(end.timestamp()) // step
        if last - first > 800:  # a very long custom period: wider slots, still whole days
            step *= (last - first) // 800 + 1
            first, last = int(start.timestamp()) // step, int(end.timestamp()) // step
        rows = self.server.history.code_counts(start_text, end_text, endpoint, step, kind)
        return {"step": step, "start": first * step, "slots": last - first + 1,
                "counts": [[slot - first, code, count] for slot, code, count in rows]}

    def _dashboard_runs(self) -> None:
        start_text, end_text, _start, _end = self._period()
        try:
            limit = min(max(int(self._query_value("limit") or 200), 1), 1000)
        except ValueError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error
        runs = self.server.history.runs(
            start_text, end_text, self._query_value("endpoint") or None, self._query_value("operation") or None, limit,
            self._query_value("kind") or None,
        )
        self._json({"runs": runs})

    def _dashboard_run(self) -> None:
        try:
            run_id = int(self._query_value("id"))
        except ValueError as error:
            raise ApiError(HTTPStatus.NOT_FOUND, "response_not_found") from error
        run = self.server.history.run(run_id)
        if run is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "response_not_found")
        self._json({"run": run})

    def _tests_run(self) -> None:
        payload = self._read_json()
        methods = payload.get("methods")
        if not isinstance(methods, list) or not methods or len(methods) > 200:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_testable_methods")
        jobs: list[test_runner.TestJob] = []
        skipped: list[dict[str, str]] = []
        for item in methods:
            if not isinstance(item, dict):
                continue
            endpoint = _string(item, "endpoint")
            operation_name = _string(item, "operation")
            job = _build_any_test_job(endpoint, operation_name, self.server.profiles, self.server.services)
            if job is None:
                skipped.append({"operation": operation_name, "reason": messages.text("test_not_ready")})
            else:
                jobs.append(job)
        if not jobs:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_testable_methods")
        if not self.server.tests.start_background(jobs, "test"):
            raise ApiError(HTTPStatus.CONFLICT, "tests_busy")
        self._json({"started": len(jobs), "skipped": skipped})

    def _tests_status(self) -> None:
        self._json({"status": self.server.tests.status()})

    def _tests_cancel(self) -> None:
        self.server.tests.cancel()
        self._json({"cancelling": True})

    def _read_only_save(self) -> None:
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        operation_name = _string(payload, "operation")
        if not self.server.services.set_read_only(endpoint, operation_name, bool(payload.get("read_only"))):
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        self._json({"saved": True})

    def _schedules_list(self) -> None:
        self._json({"schedules": self.server.schedules.load()})

    def _schedules_save(self) -> None:
        payload = self._read_json()
        try:
            interval = payload.get("interval_minutes")
            entries = self.server.schedules.save(
                _string(payload, "id"),
                _string(payload, "name"),
                int(interval) if isinstance(interval, (int, str)) and str(interval).lstrip("-").isdigit() else interval,
                payload.get("methods"),
                bool(payload.get("enabled", True)),
                self.server.services.is_read_only,
                clock.utc_now(),
            )
        except schedule_store.ScheduleError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "schedule_not_saved") from error
        self._json({"schedules": entries})

    def _schedules_delete(self) -> None:
        payload = self._read_json()
        try:
            entries = self.server.schedules.delete(_string(payload, "id"))
        except schedule_store.ScheduleError as error:
            raise ApiError(HTTPStatus.NOT_FOUND, error.code) from error
        self._json({"schedules": entries})

    def _bale_get(self) -> None:
        self._json({"bale": self.server.bale.view()})

    def _bale_save(self) -> None:
        payload = self._read_json()
        token = payload.get("token")
        try:
            self.server.bale.save(
                token if isinstance(token, str) else None,
                payload.get("recipients", ""),
                payload.get("daily_time", "08:00"),
            )
        except bale_store.BaleSettingsError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code) from error
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "bale_not_saved") from error
        self._json({"bale": self.server.bale.view()})

    def _bale_test(self) -> None:
        config = self.server.bale.load()
        if not config.get("token") or not config.get("recipients"):
            raise ApiError(HTTPStatus.BAD_REQUEST, "bale_not_configured")
        text = "پیام آزمایشی از API Lab: اتصال گزارش بله برقرار است."
        sent, failed = 0, []
        for chat_id in config["recipients"]:
            try:
                bale_client.send_text(config["token"], chat_id, text)
                sent += 1
            except bale_client.BaleError as error:
                failed.append({"recipient": chat_id, "reason": str(error)})
        self._json({"sent": sent, "failed": failed})

    # ----- the account card of this installation (username, display name, email) -----
    def _user_profile_get(self) -> None:
        self._json({"profile": user_profile.load(settings.data_root())})

    def _user_profile_save(self) -> None:
        payload = self._read_json()
        try:
            card = user_profile.save(settings.data_root(), payload)
        except user_profile.ProfileError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, field=error.field) from error
        except OSError as error:
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "user_profile_save_failed") from error
        self._json({"profile": card})

    # ----- export and import -----

    def _export(self) -> None:
        scope = self._query_value("scope")
        endpoint = self._query_value("endpoint")
        operation_name = self._query_value("operation")
        if scope not in ("service", "method") or not endpoint or (scope == "method" and not operation_name):
            raise ApiError(HTTPStatus.BAD_REQUEST, "export_scope")
        document = self._export_document(scope, endpoint, operation_name)
        body = json.dumps(document, ensure_ascii=False, indent=2).encode("utf-8")
        label = document["services"][0]["name"] or "service"
        if scope == "method":
            label = f"{label} - {operation_name}"
        filename = f"export {scope} - {label}.json"
        self._send(
            HTTPStatus.OK,
            body,
            "application/json; charset=utf-8",
            extra_headers={"Content-Disposition": f"attachment; filename=\"export.json\"; filename*=UTF-8''{quote(filename)}"},
        )

    def _export_document(self, scope: str, endpoint: str, operation_name: str) -> dict[str, Any]:
        key = normalize_endpoint(endpoint)
        record = self.server.services.record(endpoint)
        if record is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "export_service_not_found")
        methods = record.get("methods", [])
        if scope == "method":
            methods = [method for method in methods if method.get("operation") == operation_name]
            if not methods:
                raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        bundles: list[dict[str, Any]] = []
        for bundle in self.server.registry.bundles.values():
            part = transfer_rules.filter_bundle(bundle, key, operation_name if scope == "method" else None)
            if part is None:
                continue
            bundles.append(part)
        # the help is kept under the key the help pages use (_endpoint_key), not the plain address
        help_key = _endpoint_key(endpoint)
        exported_methods = []
        for method in methods:
            item = {name: value for name, value in method.items() if name != "profile_id"}
            item["help"] = self.server.helps.method_help(help_key, str(method.get("operation") or ""))
            exported_methods.append(item)
        return {
            "format": transfer_rules.FORMAT,
            "version": transfer_rules.VERSION,
            "scope": scope,
            "exported_at": clock.utc_now(),
            "warning": transfer_rules.SECRET_WARNING,
            "bundles": bundles,
            "services": [{
                "endpoint": record.get("endpoint", endpoint),
                "name": record.get("name") or record.get("discovered_name") or "",
                "settings": record.get("settings", {}),
                "help": self.server.helps.service_help(help_key),
                "methods": exported_methods,
            }],
        }

    def _import_app(self) -> None:
        document = self._read_json()
        try:
            transfer_rules.check_app_document(document)
        except transfer_rules.TransferError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        self._json(_import_application_document(self.server, document))

    def _rest_services(self) -> None:
        """The REST tab's sidebar: only services that have at least one REST method."""
        services = [service for service in self.server.services.services("rest") if service["methods"]]
        self._json({"services": services})

    def _rest_method(self) -> None:
        """One saved REST definition for the editor, with the secrets blanked (an empty field keeps the stored secret)."""
        endpoint = self._query_value("endpoint")
        operation_name = self._query_value("operation")
        record = self.server.services.record(endpoint)
        method = next(
            (item for item in (record or {}).get("methods", [])
             if item.get("operation") == operation_name and item.get("kind") == "rest"),
            None,
        )
        if method is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "method_not_saved")
        definition = rest_rules.strip_secrets(method)
        definition["endpoint"] = endpoint
        self._json({"definition": definition})

    def _rest_execute(self) -> None:
        """An ad-hoc call from the editor: nothing is saved, the response and the rule matches come back."""
        payload = self._read_json()
        try:
            definition = rest_rules.normalize_definition(payload.get("definition"))
        except rest_rules.RestRuleError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        stored = _stored_rest_method(self.server, _string(payload, "endpoint"), _string(payload, "operation"))
        rest_rules.keep_stored_secrets(definition, stored)
        request = rest_rules.build_request("", definition)
        if not rest_rules.is_safe_definition_url(request.url):
            raise ApiError(HTTPStatus.BAD_REQUEST, "rest_url_invalid")
        method = {
            "operation": "", "title": payload.get("title") or "اجرای بدون ذخیره",
            "result": definition["result"],
        }
        base = _rest_base_url(request.url)
        called_at = clock.utc_now()
        outcome, result = _run_rest_request(
            self.server, base, method, request, "", timeout=_timeout_seconds(payload),
        )
        self.server.last_rest_body = result.body  # the Excel download of the single call reads it
        self._json({
            "call_log": rest_rules.build_call_log(request, result, outcome, called_at),
            "sent": result.sent,
            "success": outcome.success,
            "http_status": result.status,
            "duration_ms": result.duration_ms,
            "problem": result.problem,
            "detail": result.detail,
            "size_bytes": result.size_bytes,
            "content_type": result.content_type,
            "response_headers": result.headers,
            "result_code": outcome.result_code,
            "result_message": outcome.result_message,
            "matches": [{"path": m.path, "op": m.op, "expected": m.expected, "actual": m.actual, "passed": m.passed}
                        for m in outcome.matches],
            "response": result.body[:rest_client.MAX_RESPONSE_BYTES],
        })

    def _rest_save(self) -> None:
        """Save (or replace) one REST method from the editor. An empty secret keeps the stored one."""
        payload = self._read_json()
        try:
            definition = rest_rules.normalize_definition(payload.get("definition"))
        except rest_rules.RestRuleError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        stored = _stored_rest_method(self.server, _string(payload, "endpoint"), _string(payload, "operation"))
        rest_rules.keep_stored_secrets(definition, stored)
        title = " ".join(str(payload.get("title") or "").split())[:80]
        if not title:
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_title_invalid")
        endpoint = _string(payload, "endpoint") or _rest_base_url(definition["path"])
        if not endpoint:
            raise ApiError(HTTPStatus.BAD_REQUEST, "rest_url_invalid")
        operation_name = _string(payload, "operation")
        if not operation_name:
            operation_name = _rest_operation_name(definition["verb"], definition["path"])
        definition["title"] = title
        if not self.server.services.save_rest(endpoint, operation_name, definition):
            raise ApiError(HTTPStatus.INTERNAL_SERVER_ERROR, "rest_not_saved")
        self._json({"endpoint": endpoint, "operation": operation_name,
                    "services": [service for service in self.server.services.services("rest") if service["methods"]]})

    def _rest_method_delete(self) -> None:
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        operation_name = _string(payload, "operation")
        record = self.server.services.record(endpoint)
        method = next(
            (item for item in (record or {}).get("methods", [])
             if item.get("operation") == operation_name and item.get("kind") == "rest"),
            None,
        )
        if method is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        if not self.server.services.remove_method(endpoint, operation_name):
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        self._json(_both_service_lists(self.server))

    def _rest_test_rules(self) -> None:
        """Evaluate success rules against a response the editor already holds, without calling the service."""
        payload = self._read_json()
        try:
            status = int(payload.get("status")) if payload.get("status") is not None else None
        except (TypeError, ValueError) as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "rest_result_invalid") from error
        try:
            rules = rest_rules._normalize_result(payload.get("rules"))
        except rest_rules.RestRuleError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        outcome = rest_rules.evaluate_response(status is not None, status, str(payload.get("body") or ""), rules)
        self._json({
            "success": outcome.success,
            "result_code": outcome.result_code,
            "result_message": outcome.result_message,
            "matches": [{"path": m.path, "op": m.op, "expected": m.expected, "actual": m.actual, "passed": m.passed}
                        for m in outcome.matches],
        })

    def _rest_method_from_query(self) -> tuple[str, dict[str, Any]]:
        """The saved REST method a batch works on, from the query string."""
        endpoint = self._query_value("endpoint")
        operation_name = self._query_value("operation")
        record = self.server.services.record(endpoint)
        method = next(
            (item for item in (record or {}).get("methods", [])
             if item.get("operation") == operation_name and item.get("kind") == "rest"),
            None,
        )
        if method is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "method_not_saved")
        return endpoint, method

    def _rest_batch_template(self) -> None:
        self._rest_method_from_query()  # the method must be saved; the file itself is blank apart from the row column
        body = excel_io.write_template([rest_rules.BATCH_INDEX_COLUMN])
        self._send(
            HTTPStatus.OK,
            body,
            _XLSX_TYPE,
            extra_headers={"Content-Disposition": 'attachment; filename="rest-template.xlsx"'},
        )

    def _rest_batch_upload(self) -> None:
        endpoint, method = self._rest_method_from_query()
        data = self._read_body(settings.MAX_UPLOAD_BYTES, "no_file")
        try:
            header, numbered = excel_io.read_sheet(data)
        except Exception as error:
            logger.warning("excel read failed: %s", type(error).__name__)
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_excel") from error
        try:
            columns = rest_rules.batch_columns(header)
        except rest_rules.RestRuleError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, column=error.detail) from error
        if not columns:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_columns_in_file")
        excel_columns = [Column(name=c["name"], type=c["type"], required=c["required"], unique=c["unique"])
                        for c in columns]
        try:
            rows = excel_rules.parse_rows(header, numbered, excel_columns)
        except excel_rules.MissingColumnError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "missing_column", column=error.column) from error
        try:
            self.server.rest_job.load(rows, {
                "endpoint": endpoint,
                "operation": method.get("operation", ""),
                "title": method.get("title", ""),
                "definition": method,
                "columns": columns,
            })
        except BusyError as error:
            raise ApiError(HTTPStatus.CONFLICT, "busy") from error
        self._json({
            "columns": [column["name"] for column in columns],
            "total": len(rows),
            "valid": sum(1 for row in rows if row.problem is None),
            "invalid": sum(1 for row in rows if row.problem is not None),
            "rows": [
                {
                    "line": row.line,
                    "values": {name: ("" if value is None else str(value)) for name, value in row.values.items()},
                    "ok": row.problem is None,
                    "message": messages.result_note(row.problem, row.problem_column, ""),
                }
                for row in rows[: settings.PREVIEW_ROW_LIMIT]
            ],
            "truncated": len(rows) > settings.PREVIEW_ROW_LIMIT,
        })

    def _rest_batch_start(self) -> None:
        job = self.server.rest_job
        context = job.loaded_context()
        definition = context.get("definition")
        if not context or not isinstance(definition, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "not_loaded")
        if not any(row.problem is None for row in job.loaded_rows()):
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_valid_rows")
        cancel_event = job.cancel_event
        payload = self._read_json() if int(self.headers.get("Content-Length") or 0) else {}
        batch_timeout = _timeout_seconds(payload)

        def work(rows: list[InputRow]) -> None:
            rest_batch_service.run_rest_batch(
                rows,
                str(context.get("endpoint", "")),
                definition,
                batch_timeout,
                cancel_event=cancel_event,
                on_result=job.record,
                method_name=str(context.get("title") or context.get("operation") or ""),
                delay_seconds=settings.DELAY_BETWEEN_REQUESTS_SECONDS,
            )

        try:
            job.start(work)
        except BusyError as error:
            raise ApiError(HTTPStatus.CONFLICT, "busy") from error
        except NotLoadedError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "not_loaded") from error
        self._json({"started": True}, HTTPStatus.ACCEPTED)

    def _rest_batch_status(self) -> None:
        self._json(_rest_status_view(self.server.rest_job.snapshot()))

    def _rest_batch_stop(self) -> None:
        self.server.rest_job.request_stop()
        self._json({"stopping": True}, HTTPStatus.ACCEPTED)

    def _rest_batch_download(self) -> None:
        snapshot = self.server.rest_job.snapshot()
        if not snapshot.results:
            raise ApiError(HTTPStatus.BAD_REQUEST, "no_results")
        names = [column["name"] for column in snapshot.columns]
        body = excel_io.write_results(snapshot.results, names)
        self._send(
            HTTPStatus.OK,
            body,
            _XLSX_TYPE,
            extra_headers={"Content-Disposition": 'attachment; filename="rest-results.xlsx"'},
        )

    def _rest_import_postman(self) -> None:
        """Import a Postman Collection v2.1 as saved REST methods, into the REST world only."""
        if self.headers.get_content_type() == "application/octet-stream":
            source = self._read_body(settings.MAX_UPLOAD_BYTES, "no_file")
        else:
            source = self._read_json(settings.MAX_UPLOAD_BYTES).get("text")
        if not isinstance(source, (str, bytes)) or not source.strip():
            raise ApiError(HTTPStatus.BAD_REQUEST, "import_invalid", detail="empty file")
        try:
            document = json.loads(source)
        except ValueError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "postman_invalid", detail=str(error)) from error
        try:
            imported = postman_import.parse_collection(document)
        except postman_import.PostmanError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        warnings = list(imported.warnings)
        # every folder of the collection is its own service, even when several folders call the same host
        saved = _save_imported_rest(
            self.server, imported.methods, lambda method: method.group, lambda method: method.service_name, warnings,
        )
        if not saved:
            raise ApiError(HTTPStatus.BAD_REQUEST, "import_no_operations")
        self._json({
            "title": imported.title, "imported": saved, "warnings": warnings,
            "services": [service for service in self.server.services.services("rest") if service["methods"]],
        })

    def _rest_response_xlsx(self) -> None:
        """The response of the last single call as an Excel file."""
        body = getattr(self.server, "last_rest_body", "")
        if not body:
            raise ApiError(HTTPStatus.BAD_REQUEST, "rest_no_response")
        self._send(HTTPStatus.OK, response_xlsx.build(body), _XLSX_TYPE,
                   extra_headers={"Content-Disposition": 'attachment; filename="rest-response.xlsx"'})

    def _rest_import_openapi(self) -> None:
        """Import an OpenAPI (JSON) document as saved REST methods, into the REST world only."""
        payload = self._read_json()
        text = payload.get("text")
        if not isinstance(text, str) or not text.strip():
            raise ApiError(HTTPStatus.BAD_REQUEST, "import_invalid", detail="empty file")
        try:
            imported = openapi_rules.parse_openapi_text(text)
        except openapi_rules.OpenApiError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        self._json(_import_openapi(self.server, imported))

    def _import_soapui(self) -> None:
        payload = self._read_json()
        text = payload.get("xml")
        if not isinstance(text, str) or not text.strip():
            raise ApiError(HTTPStatus.BAD_REQUEST, "import_invalid", detail="empty file")
        try:
            project = transfer_rules.parse_soapui_project(text)
        except transfer_rules.TransferError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code, detail=error.detail) from error
        self._json(_import_soapui_project(self.server, project))

    def _shutdown(self) -> None:
        self.server.job.request_stop()
        self._json({"closing": True})
        # Shut down from another thread: serve_forever() runs on the main thread and must return.
        threading.Thread(target=self.server.shutdown, name="shutdown", daemon=True).start()

    def _read_wsdl(self, endpoint: str, transport_headers: dict[str, str]) -> wsdl_rules.DiscoveredService:
        try:
            text = soap_client.fetch_text(_wsdl_url(endpoint), settings.REQUEST_TIMEOUT_SECONDS, transport_headers)
        except TransportError as error:
            if str(error) in ("HTTP 401", "HTTP 403"):
                raise ApiError(HTTPStatus.UNAUTHORIZED, "auth_required") from error
            raise ApiError(HTTPStatus.BAD_REQUEST, "wsdl_fetch_failed", detail=str(error)) from error
        except ValueError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "wsdl_fetch_failed", detail=str(error)) from error
        try:
            return wsdl_rules.parse_wsdl(text, base_url=_wsdl_url(endpoint), fetch_schema=_schema_reader(transport_headers))
        except wsdl_rules.WsdlError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "wsdl_invalid", detail=str(error)) from error

    def _discover(self) -> None:
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        if not endpoint:
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")
        transport_headers = {**_transport_headers(payload), **_supplied_headers(payload)}
        # a saved method opened from the sidebar reuses the WSDL read a moment ago; "دریافت متدها" always reads it again
        recent = time.monotonic() - self.server.discovered_at.get(endpoint, -_DISCOVERY_CACHE_SECONDS)
        current = None  # the snapshot of a WSDL read now; None when the copy of a moment ago was reused
        changes = None  # what differs from the snapshot kept before; None when there was nothing to compare with
        if payload.get("cached") and endpoint in self.server.discovered and recent < _DISCOVERY_CACHE_SECONDS:
            service = self.server.discovered[endpoint]
        else:
            # the snapshot of the last fresh read is kept with the service; a service saved before that was kept
            # falls back to the read made earlier in this session
            previous = self.server.services.schema(endpoint)
            if previous is None and endpoint in self.server.discovered:
                previous = schema_diff.snapshot(self.server.discovered[endpoint])
            service = self._read_wsdl(endpoint, transport_headers)
            self.server.discovered_at[endpoint] = time.monotonic()
            current = schema_diff.snapshot(service)
            changes = schema_diff.compare(previous, current) if previous is not None else None
        self.server.discovered[endpoint] = service
        self.server.services.remember_discovery(endpoint, service.name, _connection_settings(payload), schema=current)
        view = _discovery_view(endpoint, service, self.server.profiles, self.server.method_names)
        if current is not None:
            view["changes"] = changes
        self._json(view)

    def _method_name(self) -> None:
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        operation_name = _string(payload, "operation")
        title = _string(payload, "title")
        if not title:
            raise ApiError(HTTPStatus.BAD_REQUEST, "draft_name_required")
        service = self.server.discovered.get(endpoint)
        if service is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "discover_first")
        if not any(item.name == operation_name for item in service.operations):
            raise ApiError(HTTPStatus.BAD_REQUEST, "operation_not_found")

        registry = self.server.registry
        profile = _saved_profile_for(endpoint, operation_name, registry.profiles)
        saved = False
        if profile is None:
            self.server.method_names[(endpoint, operation_name)] = title
        else:
            bundle_id, service_index, method_index = registry.origins[profile.id]
            bundle = _copy.deepcopy(registry.bundles[bundle_id])
            bundle["services"][service_index]["methods"][method_index]["title"] = title
            saved = registry.is_saved_file(bundle_id)
            try:
                registry.put(bundle, save=saved)
            except ProfileError as error:
                raise ApiError(HTTPStatus.BAD_REQUEST, "draft_invalid", detail=str(error)) from error
        self._json({"operation": operation_name, "display_name": title, "saved": saved})

    def _draft(self) -> None:
        payload = self._read_json()
        endpoint = _string(payload, "endpoint")
        service = self.server.discovered.get(endpoint)
        if service is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "discover_first")
        operation_name = _string(payload, "operation")
        operation = next((item for item in service.operations if item.name == operation_name), None)
        if operation is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "operation_not_found")
        title = _string(payload, "title")
        save = bool(payload.get("save"))
        if save and not title:
            raise ApiError(HTTPStatus.BAD_REQUEST, "draft_name_required")
        raw_constants = payload.get("constants") if isinstance(payload.get("constants"), dict) else {}
        constants = {str(name): str(value) for name, value in raw_constants.items()}
        transport = _draft_transport(payload)
        headers = _draft_headers(payload)
        service_username = _string(payload, "service_username")
        service_password = str(payload.get("service_password") or "")
        registry = self.server.registry
        bundle_id = _string(payload, "bundle_id")
        try:
            method = draft_rules.build_method(operation, constants, title)
            service_part = {
                "name": service.name or endpoint,
                "endpoint": endpoint,
                "transport": transport,
                "credentials": {"username": service_username, "password": service_password},
                "headers": headers,
            }
            if bundle_id and bundle_id in registry.bundles:
                base = _copy.deepcopy(registry.bundles[bundle_id])
            else:
                seed = f"{endpoint}|{operation.name}|{title}"
                bundle_id = (
                    profile_store.new_bundle_id(title or operation.name, seed)
                    if save
                    else f"session-{hashlib.sha1(seed.encode('utf-8')).hexdigest()[:8]}"
                )
                base = {"id": bundle_id, "title": title or service.name or operation.name, "services": []}
            bundle = attach_method(base, service_part, method)
            bundle["id"] = bundle_id
            registry.put(bundle, save=save)
            located = locate_method(bundle, endpoint, operation.name)
        except ProfileError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "draft_invalid", detail=str(error)) from error
        if located is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "draft_invalid", detail="method not found after saving")
        profile = registry.profiles[runtime_id(bundle_id, *located)]
        self._json({**_summary(profile), "saved": save, "bundle_id": bundle_id, "constants": constants})

    # ----- saved form profiles: the whole SOAP or REST form (see form_profile_store) -----

    def _form_profile_call(self, action: Callable[[], Any]) -> Any:
        try:
            return action()
        except form_profile_rules.FormProfileError as error:
            if error.code == "form_profile_not_found":
                status = HTTPStatus.NOT_FOUND
            elif error.code in ("form_profile_store_broken", "form_profile_not_saved", "secret_unavailable"):
                status = HTTPStatus.INTERNAL_SERVER_ERROR
            else:
                status = HTTPStatus.BAD_REQUEST
            raise ApiError(status, error.code, detail=error.detail) from error

    def _form_profile_list(self) -> None:
        kind = self._query_value("kind") or None
        profiles = self._form_profile_call(lambda: self.server.form_profiles.list(kind))
        manager = self.server.workspace
        self._json({"profiles": profiles, "active": manager.active if manager else ""})

    def _form_profile_get(self) -> None:
        """Both forms of a profile; with ?kind= only that form, in the shape of the first version."""
        profile_id = self._query_value("id")
        kind = self._query_value("kind") or None
        if kind:
            self._json(self._form_profile_call(lambda: self.server.form_profiles.get(profile_id, kind)))
            return
        self._json(self._form_profile_call(lambda: self.server.form_profiles.get_all(profile_id)))

    def _form_profile_create(self) -> None:
        payload = self._read_json()
        created = self._form_profile_call(
            lambda: self.server.form_profiles.create(payload.get("kind"), payload.get("name"), payload.get("avatar")),
        )
        self._save_account(created["id"], payload)
        self._activate_workspace(created["id"])  # the new profile starts with an empty workspace and opens at once
        self._json(created)

    def _form_profile_save(self) -> None:
        payload = self._read_json(settings.MAX_PROFILE_BYTES)
        profile_id = _string(payload, "id")
        if "states" in payload:
            saved = self._form_profile_call(lambda: self.server.form_profiles.save_many(profile_id, payload.get("states")))
        else:
            saved = self._form_profile_call(
                lambda: self.server.form_profiles.save(profile_id, payload.get("state"), payload.get("kind")),
            )
        self._json(saved)

    def _form_profile_rename(self) -> None:
        payload = self._read_json()
        profile_id = _string(payload, "id")
        renamed = self._form_profile_call(lambda: self.server.form_profiles.rename(profile_id, payload.get("name"), payload.get("avatar")))
        self._save_account(profile_id, payload)
        self._json(renamed)

    def _save_account(self, profile_id: str, values: dict[str, Any]) -> None:
        if "username" in values:
            self._form_profile_call(lambda: self.server.form_profiles.set_account(
                profile_id, values.get("username"), values.get("email")))

    def _form_profile_delete(self) -> None:
        payload = self._read_json()
        profile_id = _string(payload, "id")
        self._form_profile_call(lambda: self.server.form_profiles.delete(profile_id))
        manager = self.server.workspace
        if manager is not None:
            remaining = [item["id"] for item in self._form_profile_call(lambda: self.server.form_profiles.list())]
            if manager.active == profile_id:
                manager.activate(remaining[0] if remaining else "")  # release the folder before it is moved aside
            manager.trash(profile_id)
        self._json({"id": profile_id, "active": manager.active if manager else ""})

    def _activate_workspace(self, profile_id: str) -> None:
        manager = self.server.workspace
        if manager is not None:
            manager.activate(profile_id)

    def _profile_activate(self) -> None:
        """Switches the whole program (services, selected services, schedules, dashboard) to another profile."""
        payload = self._read_json()
        profile_id = _string(payload, "id")
        known = [item["id"] for item in self._form_profile_call(lambda: self.server.form_profiles.list())]
        if profile_id not in known:
            raise ApiError(HTTPStatus.NOT_FOUND, "form_profile_not_found")
        self._activate_workspace(profile_id)
        self._json({"active": profile_id})

    def _profile_backup_export(self) -> None:
        """The backup file of a profile: its forms and its whole workspace. ?secrets=1 keeps passwords and tokens."""
        profile_id = self._query_value("id")
        with_secrets = self._query_value("secrets") == "1"
        manager = self.server.workspace
        if manager is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "backup_unavailable")
        exported = self._form_profile_call(lambda: self.server.form_profiles.export_states(profile_id, with_secrets))
        document = profile_backup.export_document(
            manager.folder(profile_id), exported["name"], exported["avatar"], exported["states"], with_secrets,
            app_version=getattr(settings, "APP_VERSION", ""),
        )
        account = self._form_profile_call(lambda: self.server.form_profiles.account(profile_id))
        if not account:  # a profile from before accounts were per profile shows the shared card
            card = user_profile.load(settings.data_root())
            account = {"username": card["username"], "email": card["email"]}
        document["profile"].update(account)
        stamp = time.strftime("%Y%m%d-%H%M")
        safe = "".join(ch for ch in exported["name"] if ch.isalnum() or ch in "-_ ").strip().replace(" ", "_") or "profile"
        body = json.dumps(document, ensure_ascii=False, indent=1).encode("utf-8")
        self._send(HTTPStatus.OK, body, "application/json; charset=utf-8", extra_headers={
            "Content-Disposition": f'attachment; filename="apilab-backup-{stamp}.json"; filename*=UTF-8\'\'{quote("backup-" + safe + "-" + stamp + ".json")}',
        })

    def _profile_backup_import(self) -> None:
        """Makes a new profile from a backup file and opens it. An existing profile is never overwritten."""
        manager = self.server.workspace
        if manager is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "backup_unavailable")
        body = self._read_body(settings.MAX_BACKUP_BYTES, "no_file")
        try:
            document = profile_backup.parse(body.decode("utf-8-sig"))
        except UnicodeDecodeError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "backup_invalid") from error
        except profile_backup.BackupError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, error.code) from error
        stores = self.server.form_profiles
        info = document["profile"]
        name = stores.free_name(str(info.get("name") or "پروفایل واردشده"))
        created = self._form_profile_call(lambda: stores.create(None, name, info.get("avatar")))
        try:
            self._form_profile_call(lambda: stores.save_many(created["id"], info.get("states") or {}))
            self._save_account(created["id"], info)
            counts = profile_backup.write_workspace(manager.folder(created["id"]), document["workspace"])
        except Exception:
            stores.delete(created["id"])  # nothing half-made is left behind
            manager.trash(created["id"])
            raise
        manager.activate(created["id"])
        self._json({**created, "imported": counts, "includes_secrets": bool(document.get("includes_secrets"))})

    # ----- helpers -----

    def _launch(self, client: SoapClient, options: BatchOptions, call_record: dict[str, Any]) -> None:
        job = self.server.job
        cancel_event = job.cancel_event
        profile = job.loaded_profile()
        if profile is None:
            raise ApiError(HTTPStatus.BAD_REQUEST, "not_loaded")

        def on_result(result: RowResult) -> None:
            job.record(result)
            self._record_call_history(result, profile, call_record)

        def work(rows: list[InputRow]) -> None:
            run_batch(
                rows,
                profile,
                options,
                client,
                cancel_event=cancel_event,
                on_result=on_result,
                delay_seconds=settings.DELAY_BETWEEN_REQUESTS_SECONDS,
            )

        try:
            job.start(work)
        except BusyError as error:
            raise ApiError(HTTPStatus.CONFLICT, "busy") from error
        except NotLoadedError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "not_loaded") from error
        self.server.services.remember_call(**call_record)
        self._json({"started": True}, HTTPStatus.ACCEPTED)

    def _record_call_history(self, result: RowResult, profile: ServiceProfile, call_record: dict[str, Any]) -> None:
        """A SOAP call made from the main page (by hand or from an Excel file) joins the dashboard history, like a test
        run and a REST call do. Rows that never left the program (a bad row, a stopped run) are not runs."""
        if not result.sent:
            return
        endpoint = call_record["endpoint"]
        try:
            self.server.history.add({
                "at": clock.utc_now(),
                "endpoint": endpoint,
                "operation": profile.operation,
                "title": profile.title,
                "service": _service_name(self.server.services.record(endpoint), endpoint),
                "source": "call" if call_record.get("mode") == "manual" else "bulk",
                "inputs": dict(result.inputs),  # the values that were sent, secrets already masked
                "sent": result.sent,
                "success": result.success,
                "http_status": result.http_status,
                "result_code": result.result_code,
                "result_message": result.result_message,
                "result_detail": result.result_detail,
                "problem": result.problem,
                "duration_ms": result.duration_ms,
                "response": result.payload,
                "kind": "",
            })
        except (OSError, sqlite3.Error):
            logger.warning("a call could not be added to the dashboard history")

    def _profile_by_id(self, profile_id: str) -> ServiceProfile:
        profile = self.server.profiles.get(profile_id)
        if profile is None:
            raise ApiError(HTTPStatus.NOT_FOUND, "profile_not_found")
        return profile

    def _profile_from_query(self) -> ServiceProfile:
        profile_id = self._query_value("profile") or self._query_value("id")
        return self._profile_by_id(profile_id)

    def _query_value(self, name: str) -> str:
        return parse_qs(urlsplit(self.path).query).get(name, [""])[0]

    def _read_body(self, limit: int, empty_code: str) -> bytes:
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, empty_code) from error
        if length <= 0:
            raise ApiError(HTTPStatus.BAD_REQUEST, empty_code)
        if length > limit:
            raise ApiError(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "file_too_large")
        return self.rfile.read(length)

    def _read_json(self, limit: int = settings.MAX_JSON_BYTES) -> dict[str, Any]:
        body = self._read_body(limit, "invalid_settings")
        try:
            data = json.loads(body)
        except ValueError as error:  # covers JSONDecodeError and UnicodeDecodeError
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error
        if not isinstance(data, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")
        return data

    def _json(self, payload: dict[str, Any], status: HTTPStatus = HTTPStatus.OK) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self._send(status, body, "application/json; charset=utf-8")

    def _send(
        self,
        status: HTTPStatus,
        body: bytes,
        content_type: str,
        extra_headers: dict[str, str] | None = None,
    ) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
        for name, value in (extra_headers or {}).items():
            self.send_header(name, value)
        self.end_headers()
        self.wfile.write(body)


_ROUTES = {
    ("GET", "/"): _Handler._index,
    ("GET", "/api/profiles"): _Handler._profiles,
    ("POST", "/api/profiles"): _Handler._save_profile,
    ("POST", "/api/upload"): _Handler._upload,
    ("POST", "/api/start"): _Handler._start,
    ("POST", "/api/manual"): _Handler._manual,
    ("POST", "/api/discover"): _Handler._discover,
    ("POST", "/api/draft"): _Handler._draft,
    ("POST", "/api/method-name"): _Handler._method_name,
    ("GET", "/api/status"): _Handler._status,
    ("GET", "/api/response"): _Handler._response,
    ("POST", "/api/stop"): _Handler._stop,
    ("GET", "/api/download"): _Handler._download,
    ("GET", "/api/template"): _Handler._template,
    ("GET", "/api/services"): _Handler._services,
    ("GET", "/api/rest/services"): _Handler._rest_services,
    ("GET", "/api/rest/method"): _Handler._rest_method,
    ("POST", "/api/rest/execute"): _Handler._rest_execute,
    ("POST", "/api/rest/save"): _Handler._rest_save,
    ("POST", "/api/rest/method/delete"): _Handler._rest_method_delete,
    ("POST", "/api/rest/test-rules"): _Handler._rest_test_rules,
    ("GET", "/api/rest/response-xlsx"): _Handler._rest_response_xlsx,
    ("POST", "/api/rest/import/postman"): _Handler._rest_import_postman,
    ("POST", "/api/rest/import/openapi"): _Handler._rest_import_openapi,
    ("GET", "/api/rest/batch/template"): _Handler._rest_batch_template,
    ("POST", "/api/rest/batch/upload"): _Handler._rest_batch_upload,
    ("POST", "/api/rest/batch/start"): _Handler._rest_batch_start,
    ("GET", "/api/rest/batch/status"): _Handler._rest_batch_status,
    ("POST", "/api/rest/batch/stop"): _Handler._rest_batch_stop,
    ("GET", "/api/rest/batch/download"): _Handler._rest_batch_download,
    ("GET", "/api/rest/batch/response"): _Handler._rest_batch_response,
    ("POST", "/api/services/method/delete"): _Handler._method_delete,
    ("POST", "/api/services/method/rename"): _Handler._method_rename,
    ("POST", "/api/services/rename"): _Handler._service_rename,
    ("POST", "/api/services/clear"): _Handler._services_clear,
    ("POST", "/api/services/delete"): _Handler._service_delete,
    ("POST", "/api/services/method/move"): _Handler._method_move,
    ("GET", "/api/groups"): _Handler._groups,
    ("POST", "/api/groups/save"): _Handler._group_save,
    ("POST", "/api/groups/delete"): _Handler._group_delete,
    ("GET", "/api/help"): _Handler._help_get,
    ("GET", "/api/dashboard/stats"): _Handler._dashboard_stats,
    ("GET", "/api/dashboard/runs"): _Handler._dashboard_runs,
    ("GET", "/api/dashboard/run"): _Handler._dashboard_run,
    ("POST", "/api/tests/run"): _Handler._tests_run,
    ("GET", "/api/tests/status"): _Handler._tests_status,
    ("POST", "/api/tests/cancel"): _Handler._tests_cancel,
    ("POST", "/api/services/read-only"): _Handler._read_only_save,
    ("GET", "/api/schedules"): _Handler._schedules_list,
    ("POST", "/api/schedules/save"): _Handler._schedules_save,
    ("POST", "/api/schedules/delete"): _Handler._schedules_delete,
    ("GET", "/api/bale"): _Handler._bale_get,
    ("POST", "/api/bale/save"): _Handler._bale_save,
    ("POST", "/api/bale/test"): _Handler._bale_test,
    ("GET", "/api/export"): _Handler._export,
    ("GET", "/api/user-profile"): _Handler._user_profile_get,
    ("POST", "/api/user-profile/save"): _Handler._user_profile_save,
    ("POST", "/api/import/app"): _Handler._import_app,
    ("POST", "/api/import/soapui"): _Handler._import_soapui,
    ("GET", "/api/form-profiles"): _Handler._form_profile_list,
    ("GET", "/api/form-profile"): _Handler._form_profile_get,
    ("POST", "/api/form-profiles/create"): _Handler._form_profile_create,
    ("POST", "/api/form-profiles/save"): _Handler._form_profile_save,
    ("POST", "/api/form-profiles/rename"): _Handler._form_profile_rename,
    ("POST", "/api/form-profiles/delete"): _Handler._form_profile_delete,
    ("POST", "/api/profiles/activate"): _Handler._profile_activate,
    ("GET", "/api/profile/backup"): _Handler._profile_backup_export,
    ("POST", "/api/profile/restore"): _Handler._profile_backup_import,
    ("POST", "/api/help/save"): _Handler._help_save,
    ("POST", "/api/help/label"): _Handler._help_label_save,
    ("GET", "/api/help/download"): _Handler._help_download,
    ("POST", "/api/shutdown"): _Handler._shutdown,
    ("POST", "/api/restart"): _Handler._restart,
    ("GET", "/api/app-update"): _Handler._app_update_check,
    ("POST", "/api/app-update"): _Handler._app_update_install,
    ("GET", "/api/app-update/progress"): _Handler._app_update_progress,
}


def create_server(job: JobState, port: int = 0) -> BatchHTTPServer:
    services = service_store.ServiceStore(settings.data_root() / "services.json")
    groups = group_store.GroupStore(settings.data_root() / "groups.json")
    helps = help_store.HelpStore(settings.data_root() / "help.json")
    history = history_store.HistoryStore(settings.data_root() / "history.db")
    schedules = schedule_store.ScheduleStore(settings.data_root() / "schedules.json")
    bale = bale_store.BaleStore(settings.data_root() / "bale.json")
    form_profiles = form_profile_store.FormProfileStore(settings.data_root() / "form_profiles.json")
    manager = workspace.WorkspaceManager(settings.data_root(), {
        "services": services, "groups": groups, "helps": helps, "history": history, "schedules": schedules, "bale": bale,
    })
    try:  # the stores follow the profile that was active when the program was closed
        manager.restore([item["id"] for item in form_profiles.list()])
    except form_profile_rules.FormProfileError:
        logger.error("the profile list could not be read; the old data paths stay in use")
    return BatchHTTPServer(
        job, settings.resource_root() / "ui", profile_store.load_registry(), services, groups, helps,
        history, schedules, bale, port, form_profiles=form_profiles, workspace_manager=manager,
    )


def _prepare_run(payload: dict[str, Any], profile: ServiceProfile) -> tuple[SoapClient, BatchOptions]:
    """Validate connection and run settings from the request. Nothing is started here."""
    endpoint = _string(payload, "endpoint")
    username = _string(payload, "username")
    password = str(payload.get("password") or "")
    raw_settings = payload.get("run_settings", {})
    if not isinstance(raw_settings, dict):
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")

    run_settings: dict[str, str] = {}
    for setting in profile.run_settings:
        raw = raw_settings.get(setting.name, setting.default)
        try:
            value = str(int(str(raw).strip())) if setting.type == "integer" else str(raw).strip()
        except ValueError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error
        run_settings[setting.name] = value

    uses_username = profile.auth.type in ("http_basic", "ws_security") or any(
        field.source == "username" for field in profile.body
    )
    uses_password = profile.auth.type != "none" or any(field.source == "password" for field in profile.body)
    if not endpoint or (uses_username and not username) or (uses_password and not password):
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")
    try:
        soap_rules.auth_headers(profile.auth, username, password)  # rejects unsafe header values early
        client = SoapClient(endpoint, _timeout_seconds(payload))
    except ValueError as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error

    return client, BatchOptions(
        username=username,
        password=password,
        run_settings=run_settings,
        extra_headers={**_transport_headers(payload), **_profile_headers(payload, profile)},
    )


def _transport_headers(payload: dict[str, Any]) -> dict[str, str]:
    """HTTP Basic credentials for transport-level auth (WSDL and SOAP calls). Empty when not enabled."""
    if not payload.get("transport_auth"):
        return {}
    username = _string(payload, "transport_username")
    password = str(payload.get("transport_password") or "")
    if not username or not password:
        raise ApiError(HTTPStatus.BAD_REQUEST, "transport_auth_incomplete")
    return soap_rules.auth_headers(Auth(type="http_basic"), username, password)


def _timeout_seconds(payload: dict[str, Any]) -> float:
    """Timeout typed in the page, limited to a sensible range; the default applies when it is missing."""
    raw = payload.get("timeout")
    if raw in (None, ""):
        return settings.REQUEST_TIMEOUT_SECONDS
    try:
        return min(max(float(raw), 1.0), 300.0)
    except (TypeError, ValueError) as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error


def _supplied_headers(payload: dict[str, Any]) -> dict[str, str]:
    """Headers typed in the page for this request, validated."""
    raw = payload.get("headers")
    if not isinstance(raw, dict):
        return {}
    try:
        return soap_rules.custom_headers({str(name): str(value or "") for name, value in raw.items()})
    except ValueError as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error


def _profile_headers(payload: dict[str, Any], profile: ServiceProfile) -> dict[str, str]:
    """Header values for a run: what the profile stores, overridden by what was typed for this run.
    Secret headers come from the values typed for this call or from the values stored with the method's run settings."""
    supplied = _supplied_headers(payload)
    resolved: dict[str, str] = {}
    for header in profile.headers:
        value = supplied.get(header.name) or header.value
        if not value:
            if header.secret:
                raise ApiError(HTTPStatus.BAD_REQUEST, "header_value_missing", name=header.name)
            continue
        resolved[header.name] = value
    return resolved


def _draft_transport(payload: dict[str, Any]) -> dict[str, str]:
    raw = payload.get("transport") if isinstance(payload.get("transport"), dict) else {}
    kind = "http_basic" if raw.get("type") == "http_basic" else "none"
    return {
        "type": kind,
        "username": str(raw.get("username") or "").strip(),
        "password": str(raw.get("password") or ""),
    }


def _draft_headers(payload: dict[str, Any]) -> list[dict[str, Any]]:
    raw = payload.get("headers")
    if not isinstance(raw, list):
        return []
    headers = []
    for item in raw:
        if not isinstance(item, dict):
            raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings")
        headers.append({
            "name": str(item.get("name") or "").strip(),
            "value": str(item.get("value") or ""),
            "secret": bool(item.get("secret")),
        })
    return headers


def _connection_settings(payload: dict[str, Any]) -> dict[str, Any]:
    """The connection settings that are kept for a service: authentication, username, password and timeout.

    Header values are not kept.
    """
    settings_part: dict[str, Any] = {
        "auth_type": "http_basic" if payload.get("transport_auth") else "none",
        "username": _string(payload, "transport_username"),
    }
    if "transport_password" in payload:
        settings_part["password"] = str(payload.get("transport_password") or "")
    if "timeout" in payload:
        settings_part["timeout"] = payload.get("timeout")
    return settings_part


def _call_record(
    payload: dict[str, Any],
    profile: ServiceProfile,
    mode: str,
    values: dict[str, object] | None = None,
    rows: list[InputRow] | None = None,
) -> dict[str, Any]:
    """The arguments for ServiceStore.remember_call: the connection, the method and the inputs that were sent."""
    record: dict[str, Any] = {
        "endpoint": _string(payload, "endpoint"),
        "settings": _connection_settings(payload),
        "operation": profile.operation,
        "title": profile.title,
        "profile_id": profile.id,
        "mode": mode,
        "values": None,
        "rows": None,
    }
    raw_settings = payload.get("run_settings")
    record["run"] = {
        "username": _string(payload, "username"),
        "password": str(payload.get("password") or ""),
        "run_settings": {str(key): str(value) for key, value in raw_settings.items()} if isinstance(raw_settings, dict) else {},
        "headers": _supplied_headers(payload),  # secret values included: they are needed to repeat the call in a test
    }
    if rows is None:
        record["values"] = {column.name: str((values or {}).get(column.name, "")) for column in profile.columns}
    else:
        record["rows"] = [
            {"line": row.line, "values": {name: str(value) for name, value in row.values.items()}}
            for row in rows
        ]
    return record


def _string(payload: dict[str, Any], key: str) -> str:
    return str(payload.get(key) or "").strip()


def _stored_rest_method(server: "BatchHTTPServer", endpoint: str, operation_name: str) -> dict[str, Any] | None:
    """The saved REST method an editor request refers to, or None for a new (unsaved) request."""
    if not endpoint or not operation_name:
        return None
    record = server.services.record(endpoint)
    return next(
        (item for item in (record or {}).get("methods", [])
         if item.get("operation") == operation_name and item.get("kind") == "rest"),
        None,
    )


def _summary(profile: ServiceProfile) -> dict[str, Any]:
    return {
        "id": profile.id,
        "service": profile.service or profile.id,
        "title": profile.title or profile.operation,
        "endpoint": profile.endpoint,
        "soap_version": profile.soap_version,
        "operation": profile.operation,
        "auth_type": profile.auth.type,
        "username_label": profile.credentials.username_label,
        "password_label": profile.credentials.password_label,
        "run_settings": [
            {"name": item.name, "label": item.label, "type": item.type, "default": item.default}
            for item in profile.run_settings
        ],
        "columns": [
            {"name": item.name, "type": item.type, "required": item.required}
            for item in profile.columns
        ],
        "endpoint_saved": profile.endpoint,
        "transport": {"type": profile.transport.type, "username": profile.transport.username},
        "service_username": profile.credentials.username,
        "headers": [
            {"name": item.name, "secret": item.secret, "value": "" if item.secret else item.value}
            for item in profile.headers
        ],
        "success_rule": (
            f"{profile.result.code_element} = {profile.result.success_value}"
            if profile.result.code_element
            else "پاسخ HTTP 2xx بدون SOAP Fault"
        ),
    }


def _display(values: dict[str, object]) -> dict[str, str]:
    return {name: "" if value is None else str(value) for name, value in values.items()}


def _rest_status_view(snapshot: rest_job_state.RestJobSnapshot) -> dict[str, Any]:
    results = snapshot.results
    succeeded = sum(1 for result in results if result.sent and result.success)
    failed = sum(1 for result in results if result.sent and not result.success)
    start = max(0, len(results) - settings.RECENT_RESULT_LIMIT)
    recent = [_result_view(result, start + offset) for offset, result in enumerate(results[start:])]
    recent.reverse()
    return {
        "status": snapshot.status,
        "stopping": snapshot.stopping,
        "error": messages.text(snapshot.error) if snapshot.error else "",
        "columns": [column["name"] for column in snapshot.columns],
        "total": snapshot.total,
        "done": len(results),
        "succeeded": succeeded,
        "failed": failed,
        "not_sent": len(results) - succeeded - failed,
        "recent": recent,
        "can_download": bool(results) and snapshot.status != RUNNING,
    }


def _preview_view(rows: list[InputRow], profile: ServiceProfile) -> dict[str, Any]:
    valid = sum(1 for row in rows if row.problem is None)
    shown = rows[: settings.PREVIEW_ROW_LIMIT]
    return {
        "columns": [column.name for column in profile.columns],
        "total": len(rows),
        "valid": valid,
        "invalid": len(rows) - valid,
        "truncated": len(rows) > len(shown),
        "rows": [
            {
                "line": row.line,
                "values": _display(row.values),
                "ok": row.problem is None,
                "message": messages.result_note(row.problem, row.problem_column, ""),
            }
            for row in shown
        ],
    }


def _status_view(snapshot: JobSnapshot) -> dict[str, Any]:
    results = snapshot.results
    succeeded = sum(1 for result in results if result.sent and result.success)
    failed = sum(1 for result in results if result.sent and not result.success)
    start = max(0, len(results) - settings.RECENT_RESULT_LIMIT)
    recent = [_result_view(result, start + offset) for offset, result in enumerate(results[start:])]
    recent.reverse()
    return {
        "status": snapshot.status,
        "stopping": snapshot.stopping,
        "error": messages.text(snapshot.error) if snapshot.error else "",
        "columns": [column.name for column in snapshot.profile.columns] if snapshot.profile else [],
        "total": snapshot.total,
        "done": len(results),
        "succeeded": succeeded,
        "failed": failed,
        "not_sent": len(results) - succeeded - failed,
        "recent": recent,
        "can_download": bool(results) and snapshot.status != RUNNING,
    }


def _result_view(result: RowResult, index: int) -> dict[str, Any]:
    if not result.sent:
        outcome = "not_sent"
    elif result.success:
        outcome = "succeeded"
    else:
        outcome = "failed"
    return {
        "index": index,
        "line": result.line,
        "values": result.values,
        "sent_at": result.sent_at,
        "outcome": outcome,
        "http_status": result.http_status,
        "result_code": result.result_code,
        "result_message": result.result_message,
        "result_detail": result.result_detail,
        "duration_ms": result.duration_ms,
        "message": messages.result_note(result.problem, result.problem_column, result.result_message),
    }


def _row_detail(index: int, result: RowResult) -> dict[str, Any]:
    """One row's full record for the details panel: what was sent, when, and the whole response."""
    return {"index": index, "line": result.line, "sent_at": result.sent_at, "request": result.request,
            "inputs": [{"name": name, "value": value} for name, value in result.inputs],
            "payload": result.payload}


def _wsdl_url(endpoint: str) -> str:
    if endpoint.lower().endswith("?wsdl"):
        return endpoint
    return endpoint + ("&" if "?" in endpoint else "?") + "WSDL"


def _build_test_job(
    endpoint: str,
    operation_name: str,
    profiles: dict[str, ServiceProfile],
    services: service_store.ServiceStore,
) -> test_runner.TestJob | None:
    """A test of a saved method, or None when it cannot be repeated (no saved inputs or run settings, or a missing secret)."""
    found = services.method_for_tests(endpoint, operation_name)
    if found is None:
        return None
    record, method = found
    profile = _saved_profile_for(endpoint, operation_name, profiles)
    if profile is None or normalize_endpoint(profile.endpoint) != normalize_endpoint(endpoint):
        return None
    manual = method.get("manual")
    run = method.get("run")
    if not manual or run is None:
        return None
    connection = record.get("settings", {})
    try:
        transport = (
            _transport_headers({
                "transport_auth": True,
                "transport_username": connection.get("username", ""),
                "transport_password": connection.get("password", ""),
            })
            if connection.get("auth_type") == "http_basic"
            else {}
        )
        profile_headers = _profile_headers({"headers": run.get("headers", {})}, profile)
        timeout = _timeout_seconds({"timeout": connection.get("timeout")})
    except ApiError:
        return None
    saved_settings = run.get("run_settings", {})
    run_settings = {
        setting.name: str(saved_settings.get(setting.name, setting.default)) for setting in profile.run_settings
    }
    host = urlsplit(endpoint).netloc
    return test_runner.TestJob(
        endpoint=endpoint,
        operation=operation_name,
        title=method.get("title") or profile.title or operation_name,
        service=record.get("name") or record.get("discovered_name") or host or endpoint,
        profile=profile,
        inputs={str(key): str(value) for key, value in (manual.get("values") or {}).items()},
        username=run.get("username", ""),
        password=run.get("password", ""),
        run_settings=run_settings,
        extra_headers={**transport, **profile_headers},
        timeout=timeout,
    )


def _service_name(record: dict[str, Any] | None, endpoint: str) -> str:
    """The name a history row shows for a service: the chosen name, the discovered one, or the address."""
    if record is None:
        return endpoint
    return record.get("name") or record.get("discovered_name") or endpoint


def _build_any_test_job(
    endpoint: str,
    operation_name: str,
    profiles: dict[str, ServiceProfile],
    services: service_store.ServiceStore,
) -> test_runner.AnyJob | None:
    """A test job for either world, decided by the saved method's kind. The single branch point."""
    found = services.method_for_tests(endpoint, operation_name)
    if found is None:
        return None
    record, method = found
    if method.get("kind") == "rest":
        host = urlsplit(endpoint).netloc
        return test_runner.RestTestJob(
            endpoint=endpoint,
            operation=operation_name,
            title=method.get("title") or operation_name,
            service=record.get("name") or record.get("discovered_name") or host or endpoint,
            definition={key: value for key, value in method.items() if key not in ("operation", "title", "kind")},
            timeout=settings.REQUEST_TIMEOUT_SECONDS,
        )
    return _build_test_job(endpoint, operation_name, profiles, services)


def _rest_job_result(server: "BatchHTTPServer", job: test_runner.RestTestJob) -> RowResult:
    """One REST test call, as a RowResult for the shared runner. The runner writes the history itself."""
    try:
        request = rest_rules.build_request(job.endpoint, job.definition)
    except rest_rules.RestRuleError as error:
        return RowResult(line=1, values={}, sent=False, success=False, http_status=None, result_code="",
                         result_message=str(error.code), result_detail="", problem="invalid_settings",
                         problem_column=None)
    outcome, result = _send_rest_request(server, job.endpoint, job.definition, request, job.service)
    return RowResult(
        line=1, values={}, sent=result.sent, success=outcome.success, http_status=result.status,
        result_code=outcome.result_code, result_message=outcome.result_message, result_detail="",
        problem=result.problem, problem_column=None, payload=result.body, duration_ms=result.duration_ms,
    )


def _send_rest_request(
    server: "BatchHTTPServer",
    endpoint: str,
    method: dict[str, Any],
    request: rest_rules.RestRequest,
    service_name: str = "",
) -> tuple[rest_rules.RestOutcome, rest_client.RestResult]:
    """One REST call: send and evaluate. No history write; the caller decides what to record."""
    if not rest_rules.is_safe_definition_url(request.url):
        return (
            rest_rules.RestOutcome(success=False, status_ok=False, result_code="", result_message=""),
            rest_client.RestResult(False, None, "", 0, "invalid_url", {}, "", 0),
        )
    result = rest_client.send(request.url, request.verb, request.headers, request.data, settings.REQUEST_TIMEOUT_SECONDS)
    outcome = rest_rules.evaluate_response(result.sent, result.status, result.body, method.get("result"))
    return outcome, result


def _run_rest_request(
    server: "BatchHTTPServer",
    endpoint: str,
    method: dict[str, Any],
    request: rest_rules.RestRequest,
    service_name: str = "",
    timeout: float | None = None,
) -> tuple[rest_rules.RestOutcome, rest_client.RestResult]:
    """One REST call through the shared pipeline: send, evaluate the saved success rules, write the history.

    The single place a REST request leaves the program, so every caller (the sidebar call, the editor's
    ad-hoc execute, and the test runner) records history the same way.
    """
    result = rest_client.send(
        request.url, request.verb, request.headers, request.data,
        settings.REQUEST_TIMEOUT_SECONDS if timeout is None else timeout,
    )
    outcome = rest_rules.evaluate_response(result.sent, result.status, result.body, method.get("result"))
    server.history.add({
        "at": clock.utc_now(),
        "endpoint": endpoint,
        "operation": method.get("operation", ""),
        "title": method.get("title") or method.get("operation", ""),
        "service": service_name or endpoint,
        "source": "rest",
        "inputs": {"verb": request.verb, "url": request.url},
        "sent": result.sent,
        "success": outcome.success,
        "http_status": result.status,
        "result_code": outcome.result_code,
        "result_message": outcome.result_message,
        "problem": result.problem,
        "duration_ms": result.duration_ms,
        "response": result.body,
        "kind": "rest",
    })
    return outcome, result


def _import_openapi(server: "BatchHTTPServer", imported: openapi_rules.OpenApiImport) -> dict[str, Any]:
    """Writes the parsed OpenAPI operations as saved REST methods. Methods without a base URL are skipped
    with a warning: a saved method must hang under a callable service address."""
    warnings = list(imported.warnings)
    with_address = [method for method in imported.methods if method.base_url]
    skipped = len(imported.methods) - len(with_address)
    # one document is one service: two documents on the same gateway do not merge into one another
    saved = _save_imported_rest(
        server, with_address, lambda method: imported.title, lambda method: imported.title or method.service_name, warnings,
    )
    if skipped:
        warnings.append(f"{skipped} عملیات بدون آدرس پایه ذخیره نشد")
    if not saved:
        raise ApiError(HTTPStatus.BAD_REQUEST, "import_no_operations")
    return {
        "title": imported.title, "imported": saved,
        "services": [service for service in server.services.services("rest") if service["methods"]],
        "warnings": warnings,
    }


def _both_service_lists(server: "BatchHTTPServer") -> dict[str, Any]:
    """The two sidebar lists, as the page keeps them: SOAP services and REST services that hold a method."""
    return {
        "services": server.services.services("soap"),
        "rest_services": [service for service in server.services.services("rest") if service["methods"]],
    }


def _save_imported_rest(
    server: "BatchHTTPServer",
    methods: Any,
    group_of: Callable[[Any], str],
    name_of: Callable[[Any], str],
    warnings: list[str],
) -> int:
    """Saves imported REST methods in one write. The service of a method is its address plus the group the file puts it
    in, so services that share one host stay apart; a repeated operation name inside one service gets a number.
    Returns how many methods were saved; what did not fit is added to the warnings."""
    items: list[dict[str, Any]] = []
    used: dict[str, set[str]] = {}
    for method in methods:
        endpoint = service_store.service_key(method.base_url, group_of(method))
        names = used.setdefault(endpoint, set())
        operation = method.operation
        counter = 2
        while operation in names:
            operation = f"{method.operation[:70]}_{counter}"
            counter += 1
        names.add(operation)
        items.append({
            "endpoint": endpoint,
            "service_name": name_of(method),
            "operation": operation,
            "definition": {
                "title": method.title, "kind": "rest", "verb": method.verb, "path": method.path,
                "base_url": method.base_url,  # the real address; the service key may carry a '#' part
                "query_params": method.query_params, "headers": method.headers,
                "body": method.body, "auth": method.auth,
                "result": {"status_min": 200, "status_max": 299, "fields": []},
            },
        })
    outcome = server.services.import_rest_methods(items)
    if not outcome["written"]:
        warnings.append("ذخیره‌ی سرویس‌ها روی دیسک انجام نشد؛ دسترسی نوشتن در پوشه‌ی data را بررسی کنید")
    if outcome["skipped_services"]:
        warnings.append(f"{outcome['skipped_services']} درخواست به‌دلیل پر بودن تعداد مجاز سرویس‌ها وارد نشد")
    if outcome["dropped_methods"]:
        warnings.append(f"{outcome['dropped_methods']} درخواست به‌دلیل پر بودن تعداد مجاز متدهای یک سرویس وارد نشد")
    return outcome["saved"]


def _rest_base_url(url: str) -> str:
    """ scheme://host of a full URL — the service a saved REST method hangs under."""
    try:
        parts = urlsplit(url.strip())
    except ValueError:
        return ""
    if parts.scheme not in ("http", "https") or not parts.netloc:
        return ""
    return f"{parts.scheme}://{parts.netloc}"


def _rest_operation_name(verb: str, path: str) -> str:
    """A stable operation name for a method saved without one: the verb and the path segments."""
    parts = urlsplit(path.strip())
    segments = [segment for segment in parts.path.split("/") if segment][:4]
    slug = "_".join(segments).replace("-", "_") or "root"
    return f"{verb.upper()}_{slug}"[:80]


def _moment(text: str) -> datetime | None:
    """A UTC-aware time from the page (ISO text). Empty text means no bound."""
    if not text:
        return None
    try:
        moment = datetime.fromisoformat(text)
    except ValueError as error:
        raise ApiError(HTTPStatus.BAD_REQUEST, "invalid_settings") from error
    return moment if moment.tzinfo else moment.replace(tzinfo=timezone.utc)


def _import_application_document(server: "BatchHTTPServer", document: dict[str, Any]) -> dict[str, Any]:
    """Writes the profiles, services, methods and help texts of an export file. Existing profiles are kept:
    a profile whose id is already in use is imported under a new id."""
    registry = server.registry
    summary: dict[str, Any] = {"bundles": 0, "services": 0, "methods": 0, "skipped": []}
    id_map: dict[str, str] = {}
    for bundle in document.get("bundles", []):
        if not isinstance(bundle, dict):
            continue
        old_id = str(bundle.get("id") or "")
        title = str(bundle.get("title") or old_id or "پروفایل وارد‌شده")
        new_id = old_id if old_id and old_id not in registry.bundles else profile_store.new_bundle_id(title, f"import|{old_id}|{time.time_ns()}")
        candidate = {**_copy.deepcopy(bundle), "id": new_id}
        try:
            registry.put(candidate, save=True)
        except ProfileError as error:
            summary["skipped"].append(f"پروفایل «{title}»: {error}")
            continue
        id_map[old_id] = new_id
        summary["bundles"] += 1

    for service in document.get("services", []):
        endpoint = str(service["endpoint"]).strip()
        settings_part = service.get("settings") if isinstance(service.get("settings"), dict) else {}
        server.services.remember_discovery(endpoint, str(service.get("name") or ""), settings_part)
        if service.get("name"):
            server.services.rename(endpoint, str(service["name"]))
        summary["services"] += 1
        # the Persian service title and description come with the service, even when no method is imported with it
        _import_service_help(server, endpoint, service.get("help"))
        for method in service.get("methods", []):
            operation_name = str(method["operation"]).strip()
            if method.get("kind") == "rest":
                server.services.remember_rest(
                    endpoint,
                    operation_name,
                    str(method.get("title") or operation_name),
                    str(method.get("verb") or "GET"),
                    str(method.get("path") or ""),
                    str(method.get("body") or ""),
                    str(method.get("rest_username") or ""),
                    str(method.get("rest_password") or ""),
                    str(method.get("media_type") or "application/json"),
                )
                _import_method_help(server, endpoint, operation_name, service.get("help"), method.get("help"))
                summary["methods"] += 1
                continue
            profile_id = _imported_profile_id(registry, id_map, endpoint, operation_name)
            if profile_id is None:
                summary["skipped"].append(f"{operation_name}: پروفایل این متد در فایل نیست")
                continue
            manual = method.get("manual") if isinstance(method.get("manual"), dict) else None
            bulk = method.get("bulk") if isinstance(method.get("bulk"), dict) else None
            server.services.remember_call(
                endpoint=endpoint,
                settings=settings_part,
                operation=operation_name,
                title=str(method.get("title") or operation_name),
                profile_id=profile_id,
                mode="manual" if manual is not None else "bulk",
                values=manual.get("values") if manual is not None else None,
                rows=bulk.get("rows") if manual is None and bulk is not None else None,
                run=method.get("run") if isinstance(method.get("run"), dict) else None,
            )
            if method.get("read_only"):
                server.services.set_read_only(endpoint, operation_name, True)
            summary["methods"] += 1
            _import_method_help(server, endpoint, operation_name, service.get("help"), method.get("help"))

    return summary


def _imported_profile_id(registry: profile_store.Registry, id_map: dict[str, str], endpoint: str, operation_name: str) -> str | None:
    for new_id in id_map.values():
        bundle = registry.bundles.get(new_id)
        if bundle is None:
            continue
        located = locate_method(bundle, endpoint, operation_name)
        if located is not None:
            profile = registry.profiles.get(runtime_id(new_id, *located))
            if profile is not None:
                return profile.id
    return None


def _import_service_help(server: "BatchHTTPServer", endpoint: str, service_help: object) -> None:
    """Keeps the Persian service title and description of an export file; invalid text is skipped, not failed."""
    if not isinstance(service_help, dict):
        return
    try:
        service = help_rules.clean_help({"service": service_help})["service"]
    except help_rules.HelpError:
        return
    if service["title"] or service["description"]:
        server.helps.save_service(_endpoint_key(endpoint), service)


def _import_method_help(
    server: "BatchHTTPServer",
    endpoint: str,
    operation_name: str,
    service_help: object,
    method_help: object,
) -> None:
    """Keeps the help texts of a method when the file has any; invalid parts are skipped, not failed."""
    if not isinstance(method_help, dict):
        return
    tree = method_help.get("tree")
    try:
        cleaned = help_rules.clean_help({
            "service": service_help if isinstance(service_help, dict) else {},
            "inputs": method_help.get("inputs") if isinstance(method_help.get("inputs"), dict) else {},
            "outputs": method_help.get("outputs") if isinstance(method_help.get("outputs"), dict) else {},
            "codes": method_help.get("codes") if isinstance(method_help.get("codes"), list) else [],
        })
        stored_tree = help_rules.tree_to_dicts(help_rules.tree_from_dicts(tree)) if isinstance(tree, list) else None
    except help_rules.HelpError:
        return
    if not any([cleaned["service"]["title"], cleaned["inputs"], cleaned["outputs"], cleaned["codes"], stored_tree]):
        return
    server.helps.save(
        _endpoint_key(endpoint),
        operation_name,
        cleaned["service"],
        {"inputs": cleaned["inputs"], "outputs": cleaned["outputs"], "codes": cleaned["codes"]},
        stored_tree,
    )


def _import_soapui_project(server: "BatchHTTPServer", project: transfer_rules.SoapUiProject) -> dict[str, Any]:
    """Imports a SoapUI project. SOAP operations become one profile: each operation's WSDL gives its fields and the
    values of its first request become the saved inputs. Only operations on the https SOAP 1.1 endpoint are taken.
    REST methods are stored with their verb, path, body and Basic credentials, and are called from the sidebar."""
    warnings = list(project.warnings)
    soap_operations, left_out = transfer_rules.select_soap_operations(project.operations)
    if left_out:
        warnings.append(f"{left_out} عملیات SOAP با آدرس غیر https یا غیر 11Endpoint اضافه نشد")
    bundle_id = profile_store.new_bundle_id(project.name, f"soapui|{project.name}|{time.time_ns()}")
    bundle: dict[str, Any] = {"id": bundle_id, "title": project.name, "services": []}
    definitions: dict[str, wsdl_rules.DiscoveredService | None] = {}
    pending: list[tuple[transfer_rules.SoapUiOperation, wsdl_rules.DiscoveredOperation, wsdl_rules.DiscoveredService]] = []
    for item in soap_operations:
        if item.definition not in definitions:
            definitions[item.definition] = _fetch_wsdl_for_import(item.definition, warnings)
        service = definitions[item.definition]
        if service is None:
            continue
        if not item.endpoint:
            warnings.append(f"{item.operation}: آدرس سرویس در فایل نیست")
            continue
        operation = _matching_operation(service, item)
        if operation is None:
            warnings.append(f"{item.operation}: در WSDL سرویس پیدا نشد")
            continue
        try:
            method = draft_rules.build_method(operation, {}, item.operation)
            service_part = {
                "name": service.name or item.endpoint,
                "endpoint": item.endpoint,
                "transport": {},
                "credentials": {"username": "", "password": ""},
                "headers": [],
            }
            bundle = attach_method(bundle, service_part, method)
        except ProfileError as error:
            warnings.append(f"{item.operation}: {error}")
            continue
        pending.append((item, operation, service))

    imported: list[dict[str, Any]] = []
    if pending:
        try:
            server.registry.put(bundle, save=True)
        except ProfileError as error:
            raise ApiError(HTTPStatus.BAD_REQUEST, "profile_invalid", detail=str(error)) from error
        for item, operation, service in pending:
            located = locate_method(bundle, item.endpoint, operation.name)
            profile = server.registry.profiles.get(runtime_id(bundle_id, *located)) if located is not None else None
            if profile is None:
                warnings.append(f"{operation.name}: پروفایل ساخته نشد")
                continue
            values = {column.name: item.sample.get(column.name, "") for column in profile.columns}
            # HTTP Basic authentication of the SoapUI request becomes the service's connection settings
            connection = (
                {"auth_type": "http_basic", "username": item.username, "password": item.password}
                if item.auth_basic and item.username else {}
            )
            server.services.remember_discovery(item.endpoint, service.name, connection)
            server.services.remember_call(
                endpoint=item.endpoint,
                settings=connection,
                operation=operation.name,
                title=operation.name,
                profile_id=profile.id,
                mode="manual",
                values=values,
                rows=None,
                run={"username": "", "password": "", "run_settings": {}, "headers": {}},
            )
            imported.append({
                "operation": operation.name,
                "endpoint": item.endpoint,
                "filled": sum(1 for column in profile.columns if values.get(column.name)),
                "fields": len(profile.columns),
            })

    rest: list[dict[str, str]] = []
    for item in project.rest_operations:
        if not item.endpoint:
            warnings.append(f"{item.name}: آدرس سرویس در فایل نیست")
            continue
        operation_name = f"{item.verb} {item.path}"
        server.services.remember_rest(
            item.endpoint,
            operation_name,
            item.name or operation_name,
            item.verb,
            item.path,
            item.body,
            item.username,
            item.password,
            item.media_type,
        )
        rest.append({"operation": operation_name, "endpoint": item.endpoint})

    if not imported and not rest:
        raise ApiError(HTTPStatus.BAD_REQUEST, "import_no_operations")
    return {"title": project.name, "imported": imported, "rest": rest, "warnings": warnings}


def _matching_operation(
    service: wsdl_rules.DiscoveredService,
    item: transfer_rules.SoapUiOperation,
) -> wsdl_rules.DiscoveredOperation | None:
    """The operation of the WSDL that the SoapUI interface calls: same name, and the same SOAP version when known."""
    candidates = service.all_operations or service.operations
    if item.soap_version:
        exact = next((op for op in candidates if op.name == item.operation and op.soap_version == item.soap_version), None)
        if exact is not None:
            return exact
    return next((op for op in candidates if op.name == item.operation), None)


def _schema_reader(headers: dict[str, str]) -> Callable[[str], str]:
    """Reads an XSD file that a WSDL imports, with the same timeout and headers as the WSDL itself."""
    return lambda url: soap_client.fetch_text(url, settings.REQUEST_TIMEOUT_SECONDS, headers)


def _fetch_wsdl_for_import(definition: str, warnings: list[str]) -> wsdl_rules.DiscoveredService | None:
    try:
        text = soap_client.fetch_text(_wsdl_url(definition), settings.REQUEST_TIMEOUT_SECONDS, {})
    except (TransportError, ValueError) as error:
        warnings.append(f"WSDL دریافت نشد ({definition}): {network_messages.explain(error)}")
        return None
    try:
        return wsdl_rules.parse_wsdl(text, base_url=_wsdl_url(definition), fetch_schema=_schema_reader({}))
    except wsdl_rules.WsdlError as error:
        warnings.append(f"WSDL معتبر نیست ({definition}): {error}")
        return None


def _endpoint_key(address: object) -> str:
    """The key used to compare service addresses: a WSDL address (…?wsdl) names the same service as the address."""
    text = normalize_endpoint(address)
    if text.lower().endswith("?wsdl"):
        text = text[: -len("?wsdl")]
    return text.rstrip("/").lower()


def _saved_profile_for(endpoint: str, operation_name: str, profiles: dict[str, ServiceProfile]) -> ServiceProfile | None:
    """The runtime method for this endpoint and operation; another service's method is used only as a fallback."""
    candidates = [profile for profile in profiles.values() if profile.operation == operation_name]
    if not candidates:
        return None
    key = normalize_endpoint(endpoint)
    same_endpoint = [profile for profile in candidates if normalize_endpoint(profile.endpoint) == key]
    return sorted(same_endpoint or candidates, key=lambda profile: profile.id)[0]


def _bundle_summary(bundle: dict[str, Any], registry: profile_store.Registry) -> dict[str, Any]:
    """What the page needs to list a bundle: its services, their settings without passwords, and their methods."""
    services = []
    for service_index, service in enumerate(bundle.get("services", [])):
        transport = service.get("transport") or {}
        credentials = service.get("credentials") or {}
        services.append({
            "index": service_index,
            "name": service.get("name", ""),
            "endpoint": service.get("endpoint", ""),
            "auth_type": transport.get("type", "none"),
            "transport_username": transport.get("username", ""),
            "username": credentials.get("username", ""),
            "headers": [
                {"name": item["name"], "secret": item["secret"], "value": "" if item["secret"] else item["value"]}
                for item in service.get("headers", [])
            ],
            "methods": [
                {
                    "id": runtime_id(bundle["id"], service_index, method_index),
                    "title": method.get("title") or method.get("operation", ""),
                    "operation": method.get("operation", ""),
                }
                for method_index, method in enumerate(service.get("methods", []))
            ],
        })
    return {
        "id": bundle["id"],
        "title": bundle.get("title") or bundle["id"],
        "persisted": registry.is_saved_file(bundle["id"]),
        "services": services,
    }


def _discovery_view(
    endpoint: str,
    service: wsdl_rules.DiscoveredService,
    profiles: dict[str, ServiceProfile],
    method_names: dict[tuple[str, str], str],
) -> dict[str, Any]:
    operations = []
    for operation in service.operations:
        profile = _saved_profile_for(endpoint, operation.name, profiles)
        display = (profile.title if profile else "") or method_names.get((endpoint, operation.name), "") or operation.name
        operations.append({
            "name": operation.name,
            "display_name": display,
            "soap_action": operation.soap_action,
            "soap_version": operation.soap_version,
            "profile_id": profile.id if profile else "",
            "fields": draft_rules.suggest_fields(operation),
        })
    return {
        "endpoint": endpoint,
        "service": service.name,
        "target_namespace": service.target_namespace,
        "wsdl_endpoint": service.endpoint,
        "operations": operations,
        "schema_notes": list(service.schema_notes),  # imported schema files that could not be read, and why
    }
