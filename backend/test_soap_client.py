import http.server
import socket
import threading
import unittest
from unittest import mock

from backend import soap_client
from backend.models import TransportError


class _Recorder:
    """Local SOAP service: records the client port of every request and the bodies it received."""
    def __init__(self, status=200, close_after=None):
        self.ports = []
        self.bodies = []
        self.status = status
        self.close_after = close_after  # close the socket after reading this many requests, without answering

        recorder = self

        class Handler(http.server.BaseHTTPRequestHandler):
            protocol_version = "HTTP/1.1"
            disable_nagle_algorithm = True

            def do_POST(self):
                size = int(self.headers.get("Content-Length", 0))
                recorder.bodies.append(self.rfile.read(size).decode("utf-8"))
                recorder.ports.append(self.client_address[1])
                if recorder.close_after is not None and len(recorder.bodies) >= recorder.close_after:
                    self.close_connection = True
                    self.connection.shutdown(socket.SHUT_RDWR)
                    return
                body = b"<ok/>" if recorder.status == 200 else b"<fault/>"
                self.send_response(recorder.status)
                self.send_header("Content-Type", "text/xml")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, *args):
                pass

        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.server.server_address[1]}/svc"
        threading.Thread(target=self.server.serve_forever, daemon=True).start()

    def stop(self):
        self.server.shutdown()
        self.server.server_close()


class KeepAliveTests(unittest.TestCase):
    def test_a_batch_reuses_one_connection(self):
        service = _Recorder()
        try:
            client = soap_client.SoapClient(service.url, 5)
            for index in range(5):
                status, body = client.post(f"<call>{index}</call>", {"Content-Type": "text/xml"})
                self.assertEqual((status, body), (200, "<ok/>"))
            client.close()
            self.assertEqual(len(set(service.ports)), 1)
            self.assertEqual(len(service.bodies), 5)
        finally:
            service.stop()

    def test_a_fault_comes_back_as_its_status_and_body(self):
        service = _Recorder(status=500)
        try:
            client = soap_client.SoapClient(service.url, 5)
            status, body = client.post("<x/>", {"Content-Type": "text/xml"})
            client.close()
            self.assertEqual((status, body), (500, "<fault/>"))
        finally:
            service.stop()

    def test_a_failed_call_is_not_repeated(self):
        service = _Recorder(close_after=1)  # the service drops the connection without answering
        try:
            client = soap_client.SoapClient(service.url, 5)
            with self.assertRaises(TransportError):
                client.post("<writing-call/>", {"Content-Type": "text/xml"})
            self.assertEqual(service.bodies, ["<writing-call/>"])  # sent once, not twice
        finally:
            service.stop()

    def test_an_unreachable_service_is_a_transport_error(self):
        with self.assertRaises(TransportError):
            soap_client.SoapClient("http://127.0.0.1:1/svc", 2).post("<x/>", {})

    def test_an_idle_connection_is_replaced(self):
        service = _Recorder()
        try:
            client = soap_client.SoapClient(service.url, 5)
            client.post("<a/>", {})
            with mock.patch.object(soap_client, "_IDLE_LIMIT_SECONDS", 0.0):
                client.post("<b/>", {})
            self.assertEqual(len(set(service.ports)), 2)
            client.close()
        finally:
            service.stop()



if __name__ == "__main__":
    unittest.main()
