import tempfile
import unittest
from pathlib import Path

from backend.service_store import ServiceStore

ENDPOINT = "https://svc.local/s.asmx"


class RenameMethodTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = ServiceStore(Path(self._dir.name) / "services.json")
        self.store.remember_discovery(ENDPOINT, "S", {})
        self.store.remember_call(endpoint=ENDPOINT, settings={}, operation="GetA", title="GetA", profile_id="p",
                                 mode="manual", values={"x": "1"}, rows=None, run=None)

    def tearDown(self):
        self._dir.cleanup()

    def test_the_shown_name_changes_and_the_call_does_not_change(self):
        self.assertTrue(self.store.rename_method(ENDPOINT, "GetA", "نام تازه"))
        method = self.store.services()[0]["methods"][0]
        self.assertEqual(method["title"], "نام تازه")
        self.assertEqual(method["operation"], "GetA")

    def test_an_unknown_method_or_service_is_refused(self):
        self.assertFalse(self.store.rename_method(ENDPOINT, "Nope", "x"))
        self.assertFalse(self.store.rename_method("https://other.local/s", "GetA", "x"))


if __name__ == "__main__":
    unittest.main()
