"""Persian parameter names and the service help: saved in the method help, kept by the export and the import.

The handlers are called with a small stand-in object instead of a running server: the stores and the rules are real.
"""

import tempfile
import types
import unittest
from http import HTTPStatus
from pathlib import Path

from backend import help_rules, web_server
from backend.help_store import HelpStore
from backend.web_server import ApiError

ENDPOINT = "https://Quota.Example.local/Service.asmx?wsdl"


class CleanLabelTests(unittest.TestCase):
    def test_label_is_one_line_and_trimmed(self):
        self.assertEqual(help_rules.clean_label("  کد   ملی \n"), "کد ملی")

    def test_empty_and_missing_labels_are_empty(self):
        self.assertEqual(help_rules.clean_label(None), "")
        self.assertEqual(help_rules.clean_label(""), "")

    def test_label_is_limited(self):
        self.assertEqual(len(help_rules.clean_label("الف" * 500)), help_rules.MAX_LABEL)

    def test_a_label_that_is_not_text_is_refused(self):
        with self.assertRaises(help_rules.HelpError):
            help_rules.clean_label(["کد"])


class HelpStoreLabelTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = HelpStore(Path(self._dir.name) / "help.json")

    def tearDown(self):
        self._dir.cleanup()

    def test_label_change_keeps_description_and_required_choice(self):
        self.store.save("e", "Op", {"title": "", "description": ""}, {
            "inputs": {"code": {"label": "قدیمی", "description": "شرح", "required": False}},
            "outputs": {"Result": "خروجی"}, "codes": [{"code": "0", "message": "ok"}],
        }, [{"name": "R"}])
        self.store.set_input_label("e", "Op", "code", "کد ملی")
        method = self.store.method_help("e", "Op")
        self.assertEqual(method["inputs"]["code"], {"label": "کد ملی", "description": "شرح", "required": False})
        self.assertEqual(method["outputs"], {"Result": "خروجی"})
        self.assertEqual(method["codes"], [{"code": "0", "message": "ok"}])
        self.assertEqual(method["tree"], [{"name": "R"}])

    def test_label_of_a_new_method_creates_the_entry(self):
        self.store.set_input_label("e", "Op", "count", "تعداد")
        self.assertEqual(self.store.method_help("e", "Op")["inputs"], {"count": {"label": "تعداد"}})

    def test_empty_label_removes_only_the_name(self):
        self.store.save("e", "Op", {"title": "", "description": ""}, {
            "inputs": {"code": {"label": "کد", "description": "شرح"}}, "outputs": {}, "codes": [],
        }, None)
        self.store.set_input_label("e", "Op", "code", "")
        self.assertEqual(self.store.method_help("e", "Op")["inputs"], {"code": {"description": "شرح"}})

    def test_empty_label_of_an_input_with_nothing_else_drops_it(self):
        self.store.set_input_label("e", "Op", "code", "کد")
        self.store.set_input_label("e", "Op", "code", "")
        self.assertEqual(self.store.method_help("e", "Op")["inputs"], {})

    def test_other_inputs_are_not_touched(self):
        self.store.set_input_label("e", "Op", "a", "الف")
        self.store.set_input_label("e", "Op", "b", "ب")
        self.assertEqual(self.store.method_help("e", "Op")["inputs"], {"a": {"label": "الف"}, "b": {"label": "ب"}})

    def test_service_title_can_be_saved_alone(self):
        self.store.save_service("e", {"title": "استعلام", "description": "شرح سرویس"})
        self.assertEqual(self.store.service_help("e"), {"title": "استعلام", "description": "شرح سرویس"})


class _Stand:
    """A stand-in for the request handler: what the label endpoint and the export use."""

    def __init__(self, helps, payload=None, fields=()):
        self.server = types.SimpleNamespace(helps=helps)
        self._payload = payload or {}
        self._fields = list(fields)
        self.sent = None

    def _read_json(self, limit=0):
        return self._payload

    def _help_source(self, endpoint, operation):
        return {"key": web_server._endpoint_key(endpoint), "operation": operation, "fields": self._fields}

    def _json(self, data):
        self.sent = data


class LabelEndpointTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.helps = HelpStore(Path(self._dir.name) / "help.json")
        self.fields = [{"name": "code"}, {"name": "request.ActivityType"}]

    def tearDown(self):
        self._dir.cleanup()

    def _post(self, payload):
        stand = _Stand(self.helps, payload, self.fields)
        web_server._Handler._help_label_save(stand)
        return stand

    def test_saves_the_name_under_the_key_the_help_pages_use(self):
        stand = self._post({"endpoint": ENDPOINT, "operation": "Op", "name": "code", "label": "کد ملی"})
        self.assertEqual(stand.sent, {"saved": True})
        self.assertEqual(self.helps.method_help(web_server._endpoint_key(ENDPOINT), "Op")["inputs"]["code"]["label"], "کد ملی")

    def test_a_dotted_name_inside_an_object_is_accepted(self):
        self._post({"endpoint": ENDPOINT, "operation": "Op", "name": "request.ActivityType", "label": "نوع فعالیت"})
        inputs = self.helps.method_help(web_server._endpoint_key(ENDPOINT), "Op")["inputs"]
        self.assertEqual(inputs["request.ActivityType"]["label"], "نوع فعالیت")

    def test_unknown_name_is_refused(self):
        with self.assertRaises(ApiError) as caught:
            self._post({"endpoint": ENDPOINT, "operation": "Op", "name": "nothing", "label": "x"})
        self.assertEqual(caught.exception.status, HTTPStatus.BAD_REQUEST)

    def test_label_that_is_not_text_is_refused(self):
        with self.assertRaises(ApiError) as caught:
            self._post({"endpoint": ENDPOINT, "operation": "Op", "name": "code", "label": ["x"]})
        self.assertEqual(caught.exception.status, HTTPStatus.BAD_REQUEST)


class ExportImportTests(unittest.TestCase):
    """The help of a service with an upper-case address and a '?wsdl' suffix must survive an export and an import."""

    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.helps = HelpStore(Path(self._dir.name) / "help.json")
        self.helps.save(web_server._endpoint_key(ENDPOINT), "Op",
                        {"title": "استعلام سهمیه", "description": "شرح"},
                        {"inputs": {"code": {"label": "کد ملی", "description": ""}}, "outputs": {}, "codes": []},
                        None)
        self.record = {"endpoint": ENDPOINT, "name": "سهمیه", "settings": {},
                       "methods": [{"operation": "Op", "kind": "soap"}]}

    def tearDown(self):
        self._dir.cleanup()

    def _export(self, scope):
        server = types.SimpleNamespace(
            services=types.SimpleNamespace(record=lambda endpoint: self.record),
            registry=types.SimpleNamespace(bundles={}),
            helps=self.helps,
        )
        return web_server._Handler._export_document(types.SimpleNamespace(server=server), scope, ENDPOINT, "Op")

    def test_method_export_carries_the_service_and_the_input_names(self):
        service = self._export("method")["services"][0]
        self.assertEqual(service["help"]["title"], "استعلام سهمیه")
        self.assertEqual(service["methods"][0]["help"]["inputs"]["code"]["label"], "کد ملی")

    def test_service_export_carries_the_names_too(self):
        service = self._export("service")["services"][0]
        self.assertEqual(service["methods"][0]["help"]["inputs"]["code"]["label"], "کد ملی")

    def test_imported_method_help_is_found_by_the_help_pages(self):
        exported = self._export("method")["services"][0]
        fresh = HelpStore(Path(self._dir.name) / "fresh.json")
        server = types.SimpleNamespace(helps=fresh)
        web_server._import_service_help(server, ENDPOINT, exported["help"])
        web_server._import_method_help(server, ENDPOINT, "Op", exported["help"], exported["methods"][0]["help"])
        key = web_server._endpoint_key(ENDPOINT)
        self.assertEqual(fresh.service_help(key)["title"], "استعلام سهمیه")
        self.assertEqual(fresh.method_help(key, "Op")["inputs"]["code"]["label"], "کد ملی")

    def test_service_title_is_imported_even_without_a_method_help(self):
        fresh = HelpStore(Path(self._dir.name) / "fresh.json")
        web_server._import_service_help(types.SimpleNamespace(helps=fresh), ENDPOINT,
                                        {"title": "سرویس بدون متد", "description": ""})
        self.assertEqual(fresh.service_help(web_server._endpoint_key(ENDPOINT))["title"], "سرویس بدون متد")

    def test_an_empty_service_help_in_the_file_changes_nothing(self):
        fresh = HelpStore(Path(self._dir.name) / "fresh.json")
        web_server._import_service_help(types.SimpleNamespace(helps=fresh), ENDPOINT, {"title": "", "description": ""})
        self.assertEqual(fresh.service_help(web_server._endpoint_key(ENDPOINT)), {"title": "", "description": ""})


if __name__ == "__main__":
    unittest.main()
