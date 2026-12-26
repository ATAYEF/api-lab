"""The request log of a batch: what was sent, when, with secrets masked (SOAP and REST)."""

import re
import unittest

import io
import json

from openpyxl import load_workbook

from backend import batch_service, excel_io, rest_rules, soap_rules
from backend.models import InputRow, row_result
from backend.output_fields import flatten_outputs
from backend.rest_rules import RestRequest


class SoapRequestLogTests(unittest.TestCase):
    def test_password_element_is_masked_and_the_rest_kept(self):
        envelope = ('<soapenv:Envelope><soapenv:Body><tns:Op><tns:Season>1404</tns:Season></tns:Op></soapenv:Body>'
                    '<wsse:Password Type="x">s3cret</wsse:Password></soapenv:Envelope>')
        text = soap_rules.describe_request("https://svc/x.asmx", {"Content-Type": "text/xml"}, envelope)
        self.assertIn("POST https://svc/x.asmx", text)
        self.assertIn("Content-Type: text/xml", text)
        self.assertIn("<tns:Season>1404</tns:Season>", text)
        self.assertNotIn("s3cret", text)

    def test_authorization_header_is_masked(self):
        text = soap_rules.describe_request("https://svc", {"Authorization": "Basic abc"}, "<e/>")
        self.assertIn("Authorization: •••", text)
        self.assertNotIn("Basic abc", text)


class SentInputsTests(unittest.TestCase):
    def test_sent_values_are_listed_by_their_element_path_and_password_is_hidden(self):
        values = [("UserID", "u"), ("Password", "s3cret"), ("request", [("ActivityType", "45"),
                  ("StuffPayehID_List", [("arr", "1"), ("arr", "2")])])]
        pairs = batch_service.flatten_inputs(values)
        self.assertIn(("UserID", "u"), pairs)
        self.assertIn(("Password", "•••"), pairs)
        self.assertIn(("request/ActivityType", "45"), pairs)
        self.assertIn(("request/StuffPayehID_List/arr", "1"), pairs)
        self.assertIn(("request/StuffPayehID_List/arr", "2"), pairs)
        self.assertNotIn("s3cret", str(pairs))

    def test_rest_inputs_are_body_fields_and_query_parameters(self):
        request = RestRequest(url="https://api.x/u?code=7", verb="POST", headers={},
                              data='{"Name": "ali", "Address": {"City": "Tehran"}, "Tags": ["a"], "Token": "t0k"}')
        pairs = dict(rest_rules.batch_inputs(request))
        self.assertEqual(pairs["?code"], "7")
        self.assertEqual(pairs["Name"], "ali")
        self.assertEqual(pairs["Address.City"], "Tehran")
        self.assertEqual(pairs["Tags[0]"], "a")
        self.assertNotIn("t0k", str(pairs))


class RestBatchRequestLogTests(unittest.TestCase):
    def test_token_and_authorization_are_masked_but_national_code_is_kept(self):
        request = RestRequest(
            url="https://api.x/users",
            verb="POST",
            headers={"Authorization": "Bearer t0k", "X-App": "api-lab", "Content-Type": "application/json"},
            data='{"NationalCode": "1234567890", "password": "pw", "Name": "ali"}',
        )
        text = rest_rules.describe_batch_request(request)
        self.assertTrue(text.startswith("POST https://api.x/users"))
        self.assertIn("X-App: api-lab", text)
        self.assertIn('"NationalCode": "1234567890"', text)
        self.assertIn('"Name": "ali"', text)
        self.assertNotIn("t0k", text)
        self.assertNotIn("pw", text)

    def test_form_body_secret_pairs_are_masked(self):
        request = RestRequest(url="https://api.x", verb="POST", headers={}, data="user=a&password=pw1&x=1")
        text = rest_rules.describe_batch_request(request)
        self.assertNotIn("pw1", text)
        self.assertIn("x=1", text)


class OutputFieldsTests(unittest.TestCase):
    def test_every_response_value_is_an_output_field_named_by_its_element(self):
        pairs = flatten_outputs('{"R": {"Result": {"ErrorCode": "0", "ErrorDesc": "ok"}}}')
        self.assertEqual(pairs, (("ErrorCode", "0"), ("ErrorDesc", "ok")))

    def test_an_object_or_a_list_is_one_field_kept_whole(self):
        pairs = flatten_outputs('{"Status": false, "Data": [{"Id": "1"}, {"Id": "2"}], "Meta": {"n": 2}}')
        self.assertEqual(pairs, (("Status", "false"), ("Data", '[{"Id":"1"},{"Id":"2"}]'), ("Meta", '{"n":2}')))

    def test_a_long_list_is_one_column_not_one_per_inner_field(self):
        items = [{"RuleUniqueId": str(i), "RuleTitle": f"t{i}"} for i in range(64)]
        pairs = flatten_outputs(json.dumps({"Data": items, "StatusCode": 0}, ensure_ascii=False))
        self.assertEqual([name for name, _ in pairs], ["Data", "StatusCode"])
        self.assertEqual(json.loads(pairs[0][1])[63]["RuleTitle"], "t63")

    def test_text_that_is_not_json_is_one_value(self):
        self.assertEqual(flatten_outputs("oops"), (("body", "oops"),))

    def test_results_file_has_method_inputs_and_one_column_per_output(self):
        first = row_result(InputRow(line=1, values={"A": "x"}), sent=True, success=True,
                                      method="WS9", sent_at="2026-12-06 07:47:49",
                                      inputs=(("UserID", "u"), ("Quota", "5")),
                                      outputs=(("ErrorCode", "0"), ("TotalQuotaUsed", "7")))
        second = row_result(InputRow(line=2, values={"A": "y"}), sent=True, success=False,
                                       method="WS9", outputs=(("ErrorCode", "1"),))
        rows = list(load_workbook(io.BytesIO(excel_io.write_results([first, second], ["A"]))).active.iter_rows(values_only=True))
        header = list(rows[0])
        self.assertIn("MethodName", header)
        self.assertIn("InputFields", header)
        self.assertIn("خروجی: ErrorCode", header)
        self.assertIn("خروجی: TotalQuotaUsed", header)
        self.assertEqual(rows[1][header.index("MethodName")], "WS9")
        self.assertEqual(rows[1][header.index("InputFields")], "UserID: u; Quota: 5")
        self.assertEqual(rows[1][header.index("خروجی: ErrorCode")], "0")
        self.assertEqual(rows[1][header.index("خروجی: TotalQuotaUsed")], "7")
        self.assertIsNone(rows[2][header.index("خروجی: TotalQuotaUsed")])




class ByteOrderMarkTests(unittest.TestCase):
    """A response that starts with a byte-order mark is still JSON: the mark is not part of the body."""

    def test_rest_body_drops_the_mark_and_stays_json(self):
        import http.server
        import json as _json
        import threading

        from backend import rest_client

        payload = "\ufeff" + _json.dumps({"Data": [{"RuleTitle": "محدودیت"}]}, ensure_ascii=False)
        data = payload.encode("utf-8")

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def log_message(self, *args):
                pass

        server = http.server.HTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            result = rest_client.send(f"http://127.0.0.1:{server.server_address[1]}/x", "GET", {}, None, 5)
        finally:
            server.shutdown()
        self.assertFalse(result.body.startswith("\ufeff"))
        self.assertEqual(_json.loads(result.body)["Data"][0]["RuleTitle"], "محدودیت")
        self.assertEqual(flatten_outputs(payload), (("Data", '[{"RuleTitle":"محدودیت"}]'),))


if __name__ == "__main__":
    unittest.main()
