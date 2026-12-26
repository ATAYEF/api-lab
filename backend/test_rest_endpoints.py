"""End-to-end smoke test of the REST endpoints through a real HTTP server.

Boots create_server on a free port with a temp data dir, then drives the whole REST flow:
save a method, list services, open it in the editor, execute ad hoc, evaluate rules, delete.
"""

import base64
import io
import json
import os
import shutil
import tempfile
import threading
import time
import unittest
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from openpyxl import load_workbook

from backend import settings, web_server
from backend.job_state import JobState


class RestEndpointsTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="soaplab-rest-")
        os.environ["QUOTABATCH_DATA_DIR"] = cls.tmp
        cls.server = web_server.create_server(JobState(), port=0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        del os.environ["QUOTABATCH_DATA_DIR"]
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _call(self, method, path, payload=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_save_list_open_execute_delete(self):
        definition = {
            "verb": "GET", "path": "http://127.0.0.1:1/nothing", "query_params": [{"name": "q", "value": "1"}],
            "headers": [], "body": {"mode": "none", "text": "", "params": []},
            "auth": {"type": "basic", "username": "u", "password": "p"},
            "result": {"status_min": 200, "status_max": 299, "fields": []},
        }
        saved = self._call("POST", "/api/rest/save", {"title": "بررسی سلامت", "definition": definition})
        self.assertTrue(saved["operation"])
        self.assertEqual(saved["endpoint"], "http://127.0.0.1:1")
        self.assertEqual(saved["services"][0]["methods"][0]["title"], "بررسی سلامت")
        self.assertEqual(saved["services"][0]["methods"][0]["verb"], "GET")

        # the editor opens the saved definition; the password is blanked
        opened = self._call("GET", f"/api/rest/method?endpoint={saved['endpoint']}&operation={saved['operation']}")
        self.assertEqual(opened["definition"]["auth"]["username"], "u")
        self.assertNotEqual(opened["definition"]["auth"]["password"], "p")

        # saving again with a blank password keeps the stored secret
        keep = dict(definition, auth={"type": "basic", "username": "u", "password": ""})
        again = self._call("POST", "/api/rest/save", {
            "endpoint": saved["endpoint"], "operation": saved["operation"],
            "title": "بررسی سلامت", "definition": keep,
        })
        self.assertEqual(again["operation"], saved["operation"])
        stored = json.loads(Path(self.tmp, "services.json").read_text(encoding="utf-8"))
        method = stored[0]["methods"][0]
        self.assertEqual(method["auth"]["password"], "p")

        # the shared call pipeline reports the unreachable host, and the history is written with kind rest
        call = self._call("POST", "/api/rest/execute", {"endpoint": saved["endpoint"], "operation": saved["operation"], "definition": definition})
        self.assertFalse(call["sent"])
        self.assertEqual(call["problem"], "connection")

        # rules are evaluated against a held response without touching the network
        preview = self._call("POST", "/api/rest/test-rules", {
            "status": 200, "body": '{"data": {"errorCode": "0"}}',
            "rules": {"status_min": 200, "status_max": 299,
                      "fields": [{"path": "data.errorCode", "op": "eq", "value": "0"}]},
        })
        self.assertTrue(preview["success"])
        self.assertEqual(preview["matches"][0]["actual"], "0")

        # the dashboard filters by kind
        runs = self._call("GET", "/api/dashboard/runs?kind=rest&limit=10")
        self.assertTrue(any(run["endpoint"] == saved["endpoint"] for run in runs["runs"]))
        soap_runs = self._call("GET", "/api/dashboard/runs?kind=soap&limit=10")
        self.assertFalse(any(run["endpoint"] == saved["endpoint"] for run in soap_runs["runs"]))

        deleted = self._call("POST", "/api/rest/method/delete",
                             {"endpoint": saved["endpoint"], "operation": saved["operation"]})
        # the deleted method is gone from every service of the REST sidebar (other tests may have saved more)
        remaining = [method for service in deleted["rest_services"] for method in service["methods"]]
        self.assertFalse(any(method["operation"] == saved["operation"] for method in remaining))

    def test_execute_validates_before_calling(self):
        try:
            self._call("POST", "/api/rest/execute", {"definition": {"verb": "STEAL", "path": "http://x.y"}})
            self.fail("expected an error")
        except urllib.error.HTTPError as error:
            self.assertEqual(error.code, 400)
            body = json.loads(error.read().decode("utf-8"))
            self.assertIn("فعل", body["error"])

    def test_soap_services_list_is_filtered_by_kind(self):
        definition = {"verb": "GET", "path": "http://127.0.0.1:1/x", "body": {"mode": "none", "text": "", "params": []},
                      "auth": {"type": "none"}, "result": {"status_min": 200, "status_max": 299, "fields": []}}
        self._call("POST", "/api/rest/save", {"title": "متد تستی", "definition": definition})
        soap = self._call("GET", "/api/services?kind=soap")
        self.assertFalse(any(method.get("kind") == "rest" for service in soap["services"] for method in service["methods"]))
        rest = self._call("GET", "/api/rest/services")
        self.assertTrue(any(method.get("kind") == "rest" for service in rest["services"] for method in service["methods"]))

    def test_rest_method_runs_as_a_test_and_lands_in_history(self):
        definition = {"verb": "GET", "path": "http://127.0.0.1:1/ping", "body": {"mode": "none", "text": "", "params": []},
                      "auth": {"type": "none"}, "result": {"status_min": 200, "status_max": 299, "fields": []}}
        saved = self._call("POST", "/api/rest/save", {"title": "بررسی سلامت REST", "definition": definition})
        started = self._call("POST", "/api/tests/run", {
            "methods": [{"endpoint": saved["endpoint"], "operation": saved["operation"]}],
        })
        self.assertEqual(started["started"], 1)
        for _ in range(50):
            status = self._call("GET", "/api/tests/status")
            if not status["status"]["running"]:
                break
            time.sleep(0.1)
        self.assertGreaterEqual(status["status"]["done"], 1)
        self.assertEqual(status["status"]["failed"], 1)  # the host is unreachable, so the test fails
        runs = self._call("GET", "/api/dashboard/runs?kind=rest&limit=10")
        self.assertTrue(any(run["operation"] == saved["operation"] for run in runs["runs"]))

    def test_rest_batch_end_to_end(self):
        # a saved method with a fixed JSON body; the file's columns are added to that body for every row
        definition = {
            "verb": "POST", "path": "http://127.0.0.1:1/users",
            "query_params": [], "headers": [],
            "body": {"mode": "json", "text": '{"source": "app"}', "params": []},
            "auth": {"type": "none"}, "result": {"status_min": 200, "status_max": 299, "fields": []},
        }
        saved = self._call("POST", "/api/rest/save", {"title": "ثبت گروهی", "definition": definition})
        query = f"endpoint={saved['endpoint']}&operation={saved['operation']}"

        # the sample file is blank apart from the row-number column
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/rest/batch/template?{query}",
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            template = response.read()
        sheet = load_workbook(io.BytesIO(template)).active
        self.assertEqual([cell.value for cell in sheet[1] if cell.value is not None], ["ردیف"])

        # the file defines the fields: every column except the row number is sent
        sheet.cell(row=1, column=2, value="Code")
        sheet.cell(row=1, column=3, value="Name")
        sheet.append([1, "1234567890", "ali"])
        sheet.append([2, "", "reza"])
        buffer = io.BytesIO()
        sheet.parent.save(buffer)
        upload = self._post_bytes(f"/api/rest/batch/upload?{query}", buffer.getvalue())
        self.assertEqual(upload["columns"], ["Code", "Name"])
        self.assertEqual(upload["total"], 2)
        self.assertEqual(upload["valid"], 2)

        self._call("POST", "/api/rest/batch/start", {})
        for _ in range(50):
            status = self._call("GET", "/api/rest/batch/status")
            if status["status"] == "finished":
                break
            time.sleep(0.1)
        self.assertEqual(status["status"], "finished")
        self.assertEqual(status["done"], 2)
        self.assertTrue(status["can_download"])

        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/rest/batch/download",
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            results = response.read()
        rows = list(load_workbook(io.BytesIO(results)).active.iter_rows(min_row=2, values_only=True))
        self.assertEqual(len(rows), 2)
        # the target host is unreachable: an unknown outcome counts as sent, like a SOAP transport failure
        # columns: Line, Code, Name, then Sent
        self.assertEqual(sorted(row[3] for row in rows), ["بله", "بله"])

    def _post_bytes(self, path, body):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=body, method="POST",
            headers={"Host": f"127.0.0.1:{self.port}",
                     "Content-Type": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_postman_import(self):
        collection = {
            "info": {"name": "Survey API",
                     "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [{
                "name": "Ops",
                "item": [{
                    "name": "List forms",
                    "request": {
                        "method": "GET",
                        "url": "http://127.0.0.1:1/forms?active=true",
                        "query": [{"key": "active", "value": "true"}],
                    },
                }],
            }],
        }
        data = self._call("POST", "/api/rest/import/postman", {"text": json.dumps(collection)})
        self.assertEqual(data["title"], "Survey API")
        self.assertEqual(data["imported"], 1)
        service = data["services"][0]
        self.assertEqual(service["name"], "Ops")
        method = service["methods"][0]
        self.assertEqual(method["verb"], "GET")
        self.assertEqual(method["title"], "List forms")


class StoredSecretEndpointTests(unittest.TestCase):
    """A saved Basic-auth method opened in the editor shows the mask; executing or saving it must send the stored password."""

    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="apilab-secret-")
        os.environ["QUOTABATCH_DATA_DIR"] = cls.tmp
        cls.seen = []

        seen = cls.seen

        class Echo(BaseHTTPRequestHandler):
            def do_GET(self):
                seen.append(self.headers.get("Authorization", ""))
                body = b"{}"
                self.send_response(200)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        cls.upstream = ThreadingHTTPServer(("127.0.0.1", 0), Echo)
        cls.upstream_port = cls.upstream.server_address[1]
        threading.Thread(target=cls.upstream.serve_forever, daemon=True).start()
        cls.server = web_server.create_server(JobState(), port=0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.upstream.shutdown()
        del os.environ["QUOTABATCH_DATA_DIR"]
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _call(self, method, path, payload=None):
        data = json.dumps(payload).encode("utf-8") if payload is not None else None
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=data, method=method,
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def test_masked_password_sends_the_stored_one(self):
        base = f"http://127.0.0.1:{self.upstream_port}"
        definition = {
            "verb": "GET", "path": f"{base}/users", "query_params": [], "headers": [],
            "body": {"mode": "none", "text": "", "params": []},
            "auth": {"type": "basic", "username": "u", "password": "stored-pw"},
            "result": {"status_min": 200, "status_max": 299, "fields": []},
        }
        saved = self._call("POST", "/api/rest/save", {"title": "کاربران", "definition": definition})
        endpoint, operation = saved["endpoint"], saved["operation"]

        opened = self._call("GET", f"/api/rest/method?endpoint={endpoint}&operation={operation}")
        self.assertEqual(opened["definition"]["auth"]["password"], "•••")  # the editor never sees the secret

        # 1) execute the opened request without retyping the password
        self.seen.clear()
        self._call("POST", "/api/rest/execute", {
            "definition": opened["definition"], "endpoint": endpoint, "operation": operation,
        })
        self.assertEqual(self.seen[-1], "Basic " + base64.b64encode(b"u:stored-pw").decode("ascii"))

        # 2) save again with the mask still in the field: the stored password must survive
        self._call("POST", "/api/rest/save", {
            "title": "کاربران", "definition": opened["definition"], "endpoint": endpoint, "operation": operation,
        })
        self.seen.clear()
        self._call("POST", "/api/rest/execute", {"definition": {**definition, "auth": {"type": "basic", "username": "u", "password": ""}}, "endpoint": endpoint, "operation": operation})
        self.assertEqual(self.seen[-1], "Basic " + base64.b64encode(b"u:stored-pw").decode("ascii"))



    def test_export_of_a_saved_method_carries_every_entered_value(self):
        from urllib.parse import quote
        base = f"http://127.0.0.1:{self.upstream_port}"
        definition = {
            "verb": "POST", "path": f"{base}/export-check", "query_params": [],
            "headers": [{"name": "X-Api-Key", "value": "HDR-SECRET", "secret": True},
                        {"name": "X-Plain", "value": "plain-val"}],
            "body": {"mode": "json", "text": '{"source": "app", "pass": "BODY-SECRET"}', "params": []},
            "auth": {"type": "basic", "username": "USR-EXPORT", "password": "PWD-EXPORT"},
            "result": {"status_min": 200, "status_max": 299, "fields": []},
        }
        saved = self._call("POST", "/api/rest/save", {"title": "خروجی کامل", "definition": definition})
        query = f"endpoint={quote(saved['endpoint'], safe='')}&operation={quote(saved['operation'])}"
        for scope in ("method", "service"):
            request = urllib.request.Request(
                f"http://127.0.0.1:{self.port}/api/export?scope={scope}&{query}",
                headers={"Host": f"127.0.0.1:{self.port}"},
            )
            with urllib.request.urlopen(request, timeout=10) as response:
                text = response.read().decode("utf-8")
            for value in ("USR-EXPORT", "PWD-EXPORT", "HDR-SECRET", "BODY-SECRET", "plain-val"):
                self.assertIn(value, text, f"{scope} export misses {value}")


if __name__ == "__main__":
    unittest.main()
