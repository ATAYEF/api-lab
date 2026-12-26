import tempfile
import unittest
from pathlib import Path

from backend.service_store import ServiceStore

ENDPOINT = "https://svc.local/s.asmx"


class RemoveMethodTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = ServiceStore(Path(self._dir.name) / "services.json")
        self.store.remember_discovery(ENDPOINT, "S", {})
        for operation in ("A", "B"):
            self.store.remember_call(endpoint=ENDPOINT, settings={}, operation=operation, title=operation,
                                     profile_id="p", mode="manual", values={"x": "1"}, rows=None, run=None)

    def tearDown(self):
        self._dir.cleanup()

    def methods(self):
        return [m["operation"] for m in self.store.services()[0]["methods"]]

    def test_only_the_chosen_method_is_removed(self):
        self.assertTrue(self.store.remove_method(ENDPOINT, "A"))
        self.assertEqual(self.methods(), ["B"])

    def test_service_stays_when_its_last_method_is_removed(self):
        self.store.remove_method(ENDPOINT, "A")
        self.store.remove_method(ENDPOINT, "B")
        self.assertEqual(len(self.store.services()), 1)
        self.assertEqual(self.methods(), [])

    def test_unknown_method_or_service_is_refused(self):
        self.assertFalse(self.store.remove_method(ENDPOINT, "Nope"))
        self.assertFalse(self.store.remove_method("https://other.local/s", "A"))


if __name__ == "__main__":
    unittest.main()
