import json
import unittest
from types import SimpleNamespace

from backend import rest_rules


def _request(headers, data):
    return rest_rules.RestRequest(url="https://svc.example/api/x", verb="POST", headers=headers, data=data)


def _result(body="{}", headers=None):
    return SimpleNamespace(sent=True, status=200, body=body, duration_ms=123, problem=None, detail="",
                           headers=headers or {"Content-Type": "application/json"}, content_type="application/json",
                           size_bytes=len(body))


def _outcome():
    return rest_rules.RestOutcome(success=True, status_ok=True, result_code="0", result_message="",
                                  matches=(rest_rules.FieldMatch("code", "eq", "0", "0", True),))


class CallLogTests(unittest.TestCase):
    def test_timing_and_identity_are_recorded(self):
        log = rest_rules.build_call_log(_request({}, None), _result(), _outcome(), "2026-12-01T10:00:00+00:00")
        self.assertEqual(log["called_at"], "2026-12-01T10:00:00+00:00")
        self.assertEqual(log["duration_ms"], 123)
        self.assertEqual(log["response"]["duration_ms"], 123)
        self.assertEqual(log["request"]["url"], "https://svc.example/api/x")
        self.assertEqual(log["result"]["matches"][0]["passed"], True)

    def test_authorization_and_api_key_headers_are_masked(self):
        headers = {"Authorization": "Basic c2VjcmV0", "X-API-Key": "abc123", "Accept": "application/json"}
        log = rest_rules.build_call_log(_request(headers, None), _result(), _outcome(), "t")
        self.assertEqual(log["request"]["headers"]["Authorization"], rest_rules.SECRET_MASK)
        self.assertEqual(log["request"]["headers"]["X-API-Key"], rest_rules.SECRET_MASK)
        self.assertEqual(log["request"]["headers"]["Accept"], "application/json")

    def test_json_body_secrets_are_masked_at_any_depth(self):
        body = json.dumps({"username": "AMN", "password": "Ata@206206", "trackingCode": "639309726674579500",
                           "nested": {"accessToken": "t0k", "items": [{"passwordotpCode": "123456"}]}}, ensure_ascii=False)
        log = rest_rules.build_call_log(_request({}, body), _result(), _outcome(), "t")
        parsed = json.loads(log["request"]["body"])
        self.assertEqual(parsed["username"], "AMN")
        self.assertEqual(parsed["password"], rest_rules.SECRET_MASK)
        self.assertEqual(parsed["trackingCode"], "639309726674579500")
        self.assertEqual(parsed["nested"]["accessToken"], rest_rules.SECRET_MASK)
        self.assertEqual(parsed["nested"]["items"][0]["passwordotpCode"], rest_rules.SECRET_MASK)
        self.assertNotIn("Ata@206206", log["request"]["body"])

    def test_empty_secret_values_stay_empty(self):
        log = rest_rules.build_call_log(_request({}, '{"password": "", "token": null}'), _result(), _outcome(), "t")
        parsed = json.loads(log["request"]["body"])
        self.assertEqual(parsed, {"password": "", "token": None})

    def test_form_body_secret_pairs_are_masked(self):
        log = rest_rules.build_call_log(_request({}, "user=ali&password=p%40ss&token=xyz"), _result(), _outcome(), "t")
        self.assertEqual(log["request"]["body"], f"user=ali&password={rest_rules.SECRET_MASK}&token={rest_rules.SECRET_MASK}")

    def test_response_body_is_complete_and_response_cookies_are_masked(self):
        big = "x" * 30000
        log = rest_rules.build_call_log(_request({}, None),
                                        _result(body=big, headers={"Set-Cookie": "sid=1", "Content-Type": "text/plain"}),
                                        _outcome(), "t")
        self.assertEqual(len(log["response"]["body"]), 30000)
        self.assertEqual(log["response"]["headers"]["Set-Cookie"], rest_rules.SECRET_MASK)
        self.assertEqual(log["response"]["headers"]["Content-Type"], "text/plain")

    def test_no_body_gives_empty_string(self):
        log = rest_rules.build_call_log(_request({}, None), _result(), _outcome(), "t")
        self.assertEqual(log["request"]["body"], "")


if __name__ == "__main__":
    unittest.main()
