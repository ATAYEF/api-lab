"""Unit tests for the REST Excel batch: the columns of the file become the JSON body, and the batch orchestration."""

import http.server
import json
import threading
import unittest

from backend import rest_batch_service, rest_rules
from backend.models import InputRow


DEFINITION = {
    "verb": "POST",
    "path": "users",
    "query_params": [{"name": "q", "value": "fixed"}],
    "headers": [{"name": "X-App", "value": "api-lab"}],
    "body": {"mode": "json", "text": '{"source": "app", "NationalCode": "fixed"}', "params": []},
    "auth": {"type": "none"},
    "result": {"status_min": 200, "status_max": 299, "fields": []},
}


class BatchColumnsTests(unittest.TestCase):
    def test_every_header_except_the_row_column_is_a_field(self):
        columns = rest_rules.batch_columns(["ردیف", "NationalCode", " Name "])
        self.assertEqual([column["name"] for column in columns], ["NationalCode", "Name"])
        self.assertTrue(all(column["type"] == "text" for column in columns))
        self.assertFalse(any(column["required"] for column in columns))

    def test_only_the_row_column_gives_no_fields(self):
        self.assertEqual(rest_rules.batch_columns(["ردیف"]), [])

    def test_duplicate_header_is_refused(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.batch_columns(["A", "B", "A"])
        self.assertEqual(caught.exception.code, "duplicate_column")


class BuildRowRequestTests(unittest.TestCase):
    def test_row_values_are_added_to_the_fixed_json_object(self):
        request = rest_rules.build_row_request(
            "https://api.x", DEFINITION, {"NationalCode": "1234567890", "Name": "ali"},
        )
        self.assertEqual(request.url, "https://api.x/users?q=fixed")
        self.assertEqual(request.headers["X-App"], "api-lab")
        self.assertEqual(request.headers["Content-Type"], "application/json; charset=utf-8")
        body = json.loads(request.data)
        self.assertEqual(body, {"source": "app", "NationalCode": "1234567890", "Name": "ali"})

    def test_row_value_replaces_a_fixed_field_with_the_same_name(self):
        request = rest_rules.build_row_request("https://api.x", DEFINITION, {"NationalCode": "7"})
        self.assertEqual(json.loads(request.data)["NationalCode"], "7")

    def test_empty_cell_is_sent_as_empty_text(self):
        request = rest_rules.build_row_request("https://api.x", DEFINITION, {"Name": None})
        self.assertEqual(json.loads(request.data)["Name"], "")

    def test_without_a_fixed_body_the_row_is_the_whole_json_body(self):
        definition = dict(DEFINITION, body={"mode": "none", "text": "", "params": []})
        request = rest_rules.build_row_request("https://api.x", definition, {"Name": "ali"})
        self.assertEqual(json.loads(request.data), {"Name": "ali"})

    def test_fixed_body_that_is_not_an_object_is_refused(self):
        definition = dict(DEFINITION, body={"mode": "json", "text": "[1, 2]", "params": []})
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.build_row_request("https://api.x", definition, {"Name": "ali"})
        self.assertEqual(caught.exception.code, "batch_body_not_object")

    def test_get_has_no_body(self):
        definition = dict(DEFINITION, verb="GET")
        request = rest_rules.build_row_request("https://api.x", definition, {"Name": "ali"})
        self.assertIsNone(request.data)

    def test_typed_authorization_header_is_sent_but_host_is_not(self):
        definition = dict(DEFINITION, headers=[{"name": "Authorization", "value": "abc"}, {"name": "Host", "value": "x"}])
        request = rest_rules.build_row_request("https://api.x", definition, {"Name": "ali"})
        self.assertEqual(request.headers["Authorization"], "abc")
        self.assertNotIn("Host", request.headers)


class _Handler(http.server.BaseHTTPRequestHandler):
    seen = []

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        body = self.rfile.read(size).decode("utf-8")
        _Handler.seen.append({"path": self.path, "body": body})
        data = b'{"ok": true}'
        self.send_response(200 if "7890" in body else 500)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, *args):
        pass


class RunRestBatchTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_rows_are_sent_in_order_with_results(self):
        _Handler.seen = []
        rows = [
            InputRow(line=1, values={"NationalCode": "111", "Name": "a"}),
            InputRow(line=2, values={"NationalCode": "7890", "Name": "b"}),
            InputRow(line=3, values={}, problem="required_empty", problem_column="NationalCode"),
        ]
        recorded = []
        results = rest_batch_service.run_rest_batch(
            rows, self.base, DEFINITION, 5,
            cancel_event=threading.Event(), on_result=recorded.append, delay_seconds=0,
        )
        self.assertEqual(len(results), 3)
        self.assertEqual(len(recorded), 3)  # every row reports, sent or not
        self.assertTrue(results[0].sent and not results[0].success)  # 111 -> HTTP 500: sent, not successful
        self.assertTrue(results[1].sent and results[1].success)
        self.assertFalse(results[2].sent)  # the invalid row never leaves the program
        self.assertEqual(results[2].problem, "required_empty")
        self.assertEqual(len(_Handler.seen), 2)
        self.assertEqual(json.loads(_Handler.seen[1]["body"])["Name"], "b")

    def test_cancelled_run_stops_sending(self):
        cancel = threading.Event()
        cancel.set()
        rows = [InputRow(line=1, values={"NationalCode": "1", "Name": "x"})]
        results = rest_batch_service.run_rest_batch(
            rows, self.base, DEFINITION, 5,
            cancel_event=cancel, on_result=lambda _result: None, delay_seconds=0,
        )
        self.assertFalse(results[0].sent)
        self.assertEqual(results[0].problem, "cancelled")


if __name__ == "__main__":
    unittest.main()
