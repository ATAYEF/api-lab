import json
import tempfile
import unittest
from pathlib import Path

from backend.service_store import ServiceStore


def _record(endpoint, kinds):
    return {"endpoint": endpoint, "discovered_name": "", "name": "", "settings": {},
            "methods": [{"operation": f"Op{i}", "title": f"Op{i}", "kind": kind} for i, kind in enumerate(kinds)]}


class ServiceTabTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "services.json"
        self.records = [
            _record("https://soap.example", ["soap", "soap"]),
            _record("https://rest.example", ["rest"]),
            _record("https://mixed.example", ["soap", "rest"]),
            _record("https://new.example", []),
        ]
        self.path.write_text(json.dumps(self.records), encoding="utf-8")
        self.store = ServiceStore(self.path)

    def tearDown(self):
        self._dir.cleanup()

    def endpoints(self, kind):
        return sorted(item["endpoint"] for item in self.store.services(kind))

    def test_soap_tab_hides_a_rest_only_service(self):
        self.assertNotIn("https://rest.example", self.endpoints("soap"))

    def test_rest_tab_hides_a_soap_only_service(self):
        self.assertNotIn("https://soap.example", self.endpoints("rest"))

    def test_a_service_with_methods_of_both_kinds_shows_in_both_tabs(self):
        self.assertIn("https://mixed.example", self.endpoints("soap"))
        self.assertIn("https://mixed.example", self.endpoints("rest"))

    def test_a_service_without_saved_methods_shows_in_both_tabs(self):
        self.assertIn("https://new.example", self.endpoints("soap"))
        self.assertIn("https://new.example", self.endpoints("rest"))

    def test_no_kind_shows_everything(self):
        self.assertEqual(len(self.store.services(None)), 4)


if __name__ == "__main__":
    unittest.main()
