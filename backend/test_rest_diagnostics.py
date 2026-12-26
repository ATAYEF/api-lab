import unittest

from backend import rest_client


class ConnectionReasonTests(unittest.TestCase):
    def test_an_unreachable_host_gives_the_reason(self):
        # port 9 on the loopback address is closed here: the connection is refused at once
        result = rest_client.send("http://127.0.0.1:9/x", "GET", {}, None, 3)
        self.assertFalse(result.sent)
        self.assertEqual(result.problem, "connection")
        self.assertTrue(result.detail)

    def test_a_good_answer_has_no_reason(self):
        import http.server
        import threading

        class Handler(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                body = b"{}"
                self.send_response(200)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            result = rest_client.send(f"http://127.0.0.1:{server.server_address[1]}/x", "GET", {}, None, 5)
        finally:
            server.shutdown()
            server.server_close()
        self.assertTrue(result.sent)
        self.assertEqual(result.detail, "")


if __name__ == "__main__":
    unittest.main()
