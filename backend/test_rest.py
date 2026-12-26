import http.server
import threading
import unittest

from backend import rest_client, rest_rules


class _Handler(http.server.BaseHTTPRequestHandler):
    seen = {}

    def _answer(self, status, data):
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("X-Probe", "yes")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def do_POST(self):
        size = int(self.headers.get("Content-Length", 0))
        _Handler.seen = {
            "auth": self.headers.get("Authorization"),
            "type": self.headers.get("Content-Type"),
            "body": self.rfile.read(size).decode("utf-8"),
        }
        if self.path.startswith("/fail"):
            self._answer(500, b'{"error": "boom"}')
        else:
            self._answer(200, b'{"ok": true}')

    def do_GET(self):
        _Handler.seen = {"auth": self.headers.get("Authorization"), "type": self.headers.get("Content-Type"), "body": ""}
        self._answer(200, b'{"ok": true}')

    def log_message(self, *args):
        pass


class RestClientTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = http.server.HTTPServer(("127.0.0.1", 0), _Handler)
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()

    def test_prepared_request_with_basic_auth_and_body(self):
        request = rest_rules.build_request(
            self.base,
            {
                "verb": "POST", "path": "/ok",
                "auth": {"type": "basic", "username": "user", "password": "pw"},
                "body": {"mode": "json", "text": '{"code": "1"}'},
            },
        )
        result = rest_client.send(request.url, request.verb, request.headers, request.data, 5)
        self.assertTrue(result.sent)
        self.assertEqual(result.status, 200)
        self.assertEqual(result.body, '{"ok": true}')
        self.assertEqual(_Handler.seen["auth"], "Basic dXNlcjpwdw==")
        self.assertEqual(_Handler.seen["body"], '{"code": "1"}')

    def test_response_headers_and_size_are_reported(self):
        result = rest_client.send(self.base + "/ok", "GET", {"Accept": "application/json"}, None, 5)
        self.assertEqual(result.headers.get("X-Probe"), "yes")
        self.assertTrue(result.headers.get("Content-Type", "").startswith("application/json"))
        self.assertEqual(result.size_bytes, len('{"ok": true}'))
        self.assertGreaterEqual(result.duration_ms, 0)

    def test_error_status_is_still_a_sent_call_with_headers(self):
        request = rest_rules.build_request(self.base, {"verb": "POST", "path": "/fail", "body": {"mode": "raw", "text": "{}"}})
        result = rest_client.send(request.url, request.verb, request.headers, request.data, 5)
        self.assertTrue(result.sent)
        self.assertEqual(result.status, 500)
        self.assertEqual(result.body, '{"error": "boom"}')
        self.assertEqual(result.headers.get("X-Probe"), "yes")

    def test_unreachable_server_is_not_sent(self):
        result = rest_client.send("http://127.0.0.1:1/x", "GET", {}, None, 2)
        self.assertFalse(result.sent)
        self.assertEqual(result.problem, "connection")

    def test_invalid_address_is_reported(self):
        result = rest_client.send("not-a-url", "GET", {}, None, 2)
        self.assertFalse(result.sent)
        self.assertEqual(result.problem, "invalid_url")

    def test_all_verbs_are_accepted_by_the_engine(self):
        for verb in ("PUT", "PATCH", "DELETE", "OPTIONS", "HEAD"):
            request = rest_rules.build_request(self.base, {"verb": verb, "path": "/ok"})
            result = rest_client.send(request.url, request.verb, request.headers, request.data, 5)
            self.assertTrue(result.sent, verb)


if __name__ == "__main__":
    unittest.main()
