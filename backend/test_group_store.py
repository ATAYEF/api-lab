import json
import tempfile
import unittest
from pathlib import Path

from backend.group_store import MAX_GROUPS, GroupError, GroupStore

A = "http://a.local/svc"
B = "https://b.local/svc"


class GroupStoreTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "groups.json"
        self.store = GroupStore(self.path)

    def tearDown(self):
        self._dir.cleanup()

    def test_group_can_hold_methods_from_different_services(self):
        groups = self.store.save("", "  مالی  ", [{"endpoint": A, "operation": "GetQuota"},
                                                  {"endpoint": B, "operation": "SetRole"}])
        self.assertEqual(groups[0]["name"], "مالی")
        self.assertEqual([item["endpoint"] for item in groups[0]["items"]], [A, B])

    def test_same_method_twice_is_kept_once_and_order_is_kept(self):
        groups = self.store.save("", "x", [{"endpoint": A, "operation": "One"},
                                           {"endpoint": B, "operation": "Two"},
                                           {"endpoint": A, "operation": "One"}])
        self.assertEqual([item["operation"] for item in groups[0]["items"]], ["One", "Two"])

    def test_edit_replaces_name_and_methods_and_keeps_the_id(self):
        first = self.store.save("", "a", [{"endpoint": A, "operation": "One"}])[0]
        edited = self.store.save(first["id"], "b", [{"endpoint": B, "operation": "Two"}])
        self.assertEqual(len(edited), 1)
        self.assertEqual(edited[0]["id"], first["id"])
        self.assertEqual(edited[0]["name"], "b")
        self.assertEqual(edited[0]["items"], [{"endpoint": B, "operation": "Two"}])

    def test_empty_group_is_allowed(self):
        self.assertEqual(self.store.save("", "خالی", [])[0]["items"], [])

    def test_rejections_write_nothing(self):
        bad_inputs = [
            (" ", []),
            ("x", "not-a-list"),
            ("x", [{"endpoint": "ftp://x", "operation": "One"}]),
            ("x", [{"endpoint": A, "operation": ""}]),
            ("x", [{"endpoint": A}]),
            ("x", ["text"]),
        ]
        for name, items in bad_inputs:
            with self.subTest(name=name, items=items), self.assertRaises(GroupError):
                self.store.save("", name, items)
        self.assertFalse(self.path.exists())

    def test_unknown_group_id_is_refused(self):
        with self.assertRaises(GroupError) as raised:
            self.store.save("missing", "x", [])
        self.assertEqual(raised.exception.code, "group_not_found")

    def test_group_limit(self):
        for index in range(MAX_GROUPS):
            self.store.save("", f"g{index}", [])
        with self.assertRaises(GroupError) as raised:
            self.store.save("", "one more", [])
        self.assertEqual(raised.exception.code, "group_limit")

    def test_delete_removes_only_the_group(self):
        keep = self.store.save("", "keep", [])[0]
        drop = self.store.save("", "drop", [])[0]
        remaining = self.store.delete(drop["id"])
        self.assertEqual([item["id"] for item in remaining], [keep["id"]])
        with self.assertRaises(GroupError):
            self.store.delete(drop["id"])

    def test_file_holds_no_password_or_settings(self):
        self.store.save("", "x", [{"endpoint": A, "operation": "One"}])
        text = self.path.read_text(encoding="utf-8")
        self.assertEqual(sorted(json.loads(text)[0]), ["id", "items", "name"])

    def test_malformed_entries_in_the_file_are_dropped(self):
        self.path.write_text(json.dumps([
            {"id": "ok", "name": "ok", "items": [{"endpoint": A, "operation": "One"}, "junk", {"endpoint": 1}]},
            {"id": 5, "name": "bad id"},
            "junk",
        ]), encoding="utf-8")
        groups = self.store.groups()
        self.assertEqual(len(groups), 1)
        self.assertEqual(groups[0]["items"], [{"endpoint": A, "operation": "One"}])

    def test_unreadable_file_is_moved_aside_not_overwritten(self):
        self.path.write_text("{not json", encoding="utf-8")
        self.assertEqual(self.store.groups(), [])
        self.assertTrue((Path(self._dir.name) / "groups.damaged.json").exists())


if __name__ == "__main__":
    unittest.main()
