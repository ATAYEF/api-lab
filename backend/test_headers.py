import tempfile
import unittest
from pathlib import Path

from backend import web_server
from backend.profile_rules import parse_profile
from backend.service_store import ServiceStore

ENDPOINT = "https://svc.local/s.asmx"


def profile():
    return parse_profile({
        "id": "p", "title": "Get", "operation": "Get", "endpoint": ENDPOINT, "service": "سرویس",
        "soap_version": "1.1", "namespace": "http://tempuri.org/", "soap_action": "", "auth": {"type": "none"},
        "credentials": {"username_label": "u", "password_label": "p"}, "run_settings": [],
        "columns": [{"name": "code", "type": "text", "required": True, "unique": False}],
        "body": [{"element": "code", "source": "column", "ref": "code"}],
        "headers": [{"name": "X-Api-Key", "value": "", "secret": True}, {"name": "X-Lang", "value": "fa", "secret": False}],
        "result": {"code_element": "Code", "success_value": "0", "message_element": "", "detail_element": ""},
    })


class HeaderStorageTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.services = ServiceStore(Path(self._dir.name) / "services.json")
        self.profile = profile()

    def tearDown(self):
        self._dir.cleanup()

    def call(self, payload):
        record = web_server._call_record(payload, self.profile, "manual", values={"code": "1"})
        self.services.remember_call(**record)

    def test_secret_header_typed_for_a_call_is_stored_with_the_run(self):
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": "s3cret-value"}, "username": "", "password": ""})
        found = self.services.method_for_tests(ENDPOINT, "Get")
        self.assertIsNotNone(found)
        self.assertEqual(found[1]["run"]["headers"], {"X-Api-Key": "s3cret-value"})

    def test_test_job_uses_the_stored_secret_header(self):
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": "s3cret-value"}})
        job = web_server._build_test_job(ENDPOINT, "Get", {ENDPOINT: self.profile}, self.services)
        self.assertIsNotNone(job)
        self.assertEqual(job.extra_headers["X-Api-Key"], "s3cret-value")
        self.assertEqual(job.extra_headers["X-Lang"], "fa")

    def test_no_stored_secret_means_the_test_is_not_ready(self):
        self.call({"endpoint": ENDPOINT, "headers": {}})
        self.assertIsNone(web_server._build_test_job(ENDPOINT, "Get", {ENDPOINT: self.profile}, self.services))

    def test_an_empty_header_field_keeps_the_stored_secret(self):
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": "first"}})
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": ""}})
        self.assertEqual(self.services.method_for_tests(ENDPOINT, "Get")[1]["run"]["headers"], {"X-Api-Key": "first"})

    def test_a_new_header_value_replaces_the_stored_one(self):
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": "first"}})
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": "second"}})
        self.assertEqual(self.services.method_for_tests(ENDPOINT, "Get")[1]["run"]["headers"], {"X-Api-Key": "second"})

    def test_stored_header_values_are_not_shown_in_the_service_list(self):
        self.call({"endpoint": ENDPOINT, "headers": {"X-Api-Key": "s3cret-value"}})
        self.assertNotIn("s3cret-value", repr(self.services.services()))


if __name__ == "__main__":
    unittest.main()
