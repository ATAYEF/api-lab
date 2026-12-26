import json
import tempfile
import unittest
from pathlib import Path

from backend.service_store import ServiceStore

ENDPOINT = "https://svc.local/s.asmx"


class ServiceCacheTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "services.json"
        self.store = ServiceStore(self.path)
        self.store.remember_discovery(ENDPOINT, "S", {"auth_type": "none"})
        self.store.remember_call(endpoint=ENDPOINT, settings={}, operation="A", title="A", profile_id="p",
                                 mode="manual", values={"x": "1"}, rows=None, run=None)

    def tearDown(self):
        self._dir.cleanup()

    def test_a_save_is_seen_at_once(self):
        self.store.remember_call(endpoint=ENDPOINT, settings={}, operation="B", title="B", profile_id="p",
                                 mode="manual", values={"x": "2"}, rows=None, run=None)
        self.assertEqual([m["operation"] for m in self.store.services()[0]["methods"]], ["B", "A"])

    def test_a_change_made_outside_the_store_is_seen(self):
        self.store.services()  # the cache holds the current file
        data = json.loads(self.path.read_text(encoding="utf-8"))
        data[0]["name"] = "changed outside"
        self.path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        self.assertEqual(self.store.services()[0]["name"], "changed outside")

    def test_changing_a_returned_test_setup_does_not_change_the_store(self):
        _record, method = self.store.method_for_tests(ENDPOINT, "A")
        method["manual"]["values"]["x"] = "tampered"
        _record, again = self.store.method_for_tests(ENDPOINT, "A")
        self.assertEqual(again["manual"]["values"]["x"], "1")

    def test_a_missing_file_gives_no_services(self):
        self.path.unlink()
        self.assertEqual(self.store.services(), [])
        self.assertFalse(self.store.is_read_only(ENDPOINT, "A"))


if __name__ == "__main__":
    unittest.main()
