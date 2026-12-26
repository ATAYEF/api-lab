"""One profile for the whole program: a workspace for each profile, and a backup file that brings it back."""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from backend import profile_backup, web_server, workspace
from backend.job_state import JobState
from backend.service_store import ServiceStore, service_key
from backend.group_store import GroupStore
from backend.schedule_store import ScheduleStore
from backend.bale_store import BaleStore
from backend.help_store import HelpStore
from backend.history_store import HistoryStore

A, B = "a" * 32, "b" * 32


def _manager(root: Path):
    stores = {
        "services": ServiceStore(root / "services.json"), "groups": GroupStore(root / "groups.json"),
        "helps": HelpStore(root / "help.json"), "history": HistoryStore(root / "history.db"),
        "schedules": ScheduleStore(root / "schedules.json"), "bale": BaleStore(root / "bale.json"),
    }
    return workspace.WorkspaceManager(root, stores), stores


def _rest(store, group, operation="GET_a"):
    store.import_rest_methods([{
        "endpoint": service_key("https://gw.local", group), "service_name": group, "operation": operation,
        "definition": {"verb": "GET", "path": "/x", "base_url": "https://gw.local", "title": operation, "auth": {"type": "none"}},
    }])


class WorkspaceTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.root = Path(self._dir.name)
        self.manager, self.stores = _manager(self.root)

    def tearDown(self):
        self._dir.cleanup()

    def names(self):
        return [item["name"] for item in self.stores["services"].services("rest")]

    def test_each_profile_sees_only_its_own_services_and_data(self):
        self.manager.activate(A)
        _rest(self.stores["services"], "Alpha")
        self.manager.activate(B)
        self.assertEqual(self.names(), [])
        _rest(self.stores["services"], "Beta")
        self.manager.activate(A)
        self.assertEqual(self.names(), ["Alpha"])
        self.manager.activate(B)
        self.assertEqual(self.names(), ["Beta"])

    def test_the_active_profile_is_remembered_for_the_next_start(self):
        self.manager.activate(B)
        again, _ = _manager(self.root)
        self.assertEqual(again.restore([A, B]), B)
        self.assertEqual(again.restore([A]), A)  # the remembered one was deleted meanwhile
        self.assertEqual(again.restore([]), "")

    def test_old_data_files_go_to_the_first_profile_only(self):
        _rest(self.stores["services"], "Old")  # made before any profile existed
        self.assertTrue((self.root / "services.json").exists())
        self.manager.activate(A)
        self.assertEqual(self.names(), ["Old"])
        self.assertTrue((self.root / "services.json.migrated").exists())
        self.assertFalse((self.root / "services.json").exists())
        self.manager.activate(B)
        self.assertEqual(self.names(), [])  # the second profile does not get a copy
        self.manager.activate("")
        self.assertEqual(self.names(), [])

    def test_a_deleted_workspace_is_moved_aside_not_erased(self):
        self.manager.activate(A)
        _rest(self.stores["services"], "Alpha")
        self.manager.activate(B)
        self.manager.trash(A)
        self.assertFalse(self.manager.exists(A))
        kept = list((self.root / "workspaces" / "_trash").glob(f"{A}-*"))
        self.assertEqual(len(kept), 1)
        self.assertTrue((kept[0] / "services.json").exists())

    def test_a_profile_id_cannot_walk_out_of_the_folder(self):
        for bad in ("../x", "a/b", "short", "Z" * 32):
            with self.assertRaises(ValueError):
                self.manager.folder(bad)


class BackupFormatTests(unittest.TestCase):
    def test_refuses_files_that_are_not_backups_or_are_newer(self):
        for text in ("not json", "[]", json.dumps({"format": "x", "version": 1})):
            with self.assertRaises(profile_backup.BackupError) as caught:
                profile_backup.parse(text)
            self.assertEqual(caught.exception.code, "backup_invalid")
        newer = json.dumps({"format": profile_backup.FORMAT, "version": profile_backup.VERSION + 1,
                            "profile": {}, "workspace": {}})
        with self.assertRaises(profile_backup.BackupError) as caught:
            profile_backup.parse(newer)
        self.assertEqual(caught.exception.code, "backup_newer")

    def test_secrets_are_blanked_at_any_depth(self):
        cleaned = profile_backup._strip([{"auth": {"type": "basic", "password": "p", "token": "t"},
                                          "headers": [{"name": "Authorization", "value": "abc"},
                                                      {"name": "Accept", "value": "json"}]}])
        self.assertEqual(cleaned[0]["auth"], {"type": "basic", "password": "", "token": ""})
        self.assertEqual(cleaned[0]["headers"], [{"name": "Authorization", "value": ""}, {"name": "Accept", "value": "json"}])


class BackupThroughTheApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="apilab-backup-")
        os.environ["QUOTABATCH_DATA_DIR"] = cls.tmp
        cls.server = web_server.create_server(JobState(), port=0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        del os.environ["QUOTABATCH_DATA_DIR"]
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _open(self, path, payload=None, raw=None):
        data = raw if raw is not None else (json.dumps(payload).encode("utf-8") if payload is not None else None)
        request = urllib.request.Request(f"http://127.0.0.1:{self.port}{path}", data=data,
                                         method="POST" if data is not None else "GET",
                                         headers={"Host": f"127.0.0.1:{self.port}"})
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.read()

    def _json(self, path, payload=None, raw=None):
        return json.loads(self._open(path, payload, raw).decode("utf-8"))

    def _collection(self):
        def req(name, path):
            return {"name": name, "request": {"method": "GET", "url": f"http://127.0.0.1:1/{path}",
                                              "header": [{"key": "Authorization", "value": "secret-hash"}]}}
        return {"info": {"name": "GW", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
                "item": [{"name": "مجوزها", "item": [req("one", "a"), req("two", "b")]}]}

    def test_full_round_trip_and_switching_between_profiles(self):
        first = self._json("/api/form-profiles/create", {"name": "Work", "avatar": "user"})
        self.assertEqual(self._json("/api/form-profiles")["active"], first["id"])
        self._json("/api/rest/import/postman", {"text": json.dumps(self._collection())})
        self._json("/api/form-profiles/save", {"id": first["id"], "states": {
            "rest": {"title": "t", "definition": {"verb": "GET", "path": "https://x.y/a", "headers": [
                {"name": "Authorization", "value": "Bearer abc"}]}}}})

        second = self._json("/api/form-profiles/create", {"name": "Home", "avatar": "user"})

        backup_with = self._json(f"/api/profile/backup?id={first['id']}&secrets=1")
        backup_without = self._json(f"/api/profile/backup?id={first['id']}")
        self.assertTrue(backup_with["includes_secrets"])
        text_with = json.dumps(backup_with, ensure_ascii=False)
        self.assertIn("secret-hash", text_with)
        self.assertIn("Bearer abc", text_with)
        text_without = json.dumps(backup_without, ensure_ascii=False)
        self.assertNotIn("secret-hash", text_without)
        self.assertNotIn("Bearer abc", text_without)
        self.assertEqual(len(backup_with["workspace"]["services"]), 1)
        self.assertEqual(len(backup_with["workspace"]["services"][0]["methods"]), 2)

        restored = self._json("/api/profile/restore", raw=json.dumps(backup_with).encode("utf-8"))
        self.assertEqual(restored["name"], "Work (2)")
        self.assertEqual(restored["imported"]["services"], 1)
        listed = self._json("/api/form-profiles")
        self.assertEqual(listed["active"], restored["id"])
        self.assertEqual([item["name"] for item in listed["profiles"]], ["Work", "Home", "Work (2)"])
        again = self._json(f"/api/form-profile?id={restored['id']}")
        self.assertEqual(again["states"]["rest"]["definition"]["path"], "https://x.y/a")
        self.assertIn("Bearer abc", json.dumps(again["states"]))
        # the restored profile has the services of the backup, the other one still has none
        self.assertEqual(len(self._json("/api/services/delete", {"endpoint": backup_with["workspace"]["services"][0]["endpoint"]})["rest_services"]), 0)
        self._json("/api/profiles/activate", {"id": second["id"]})
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self._json("/api/services/delete", {"endpoint": backup_with["workspace"]["services"][0]["endpoint"]})
        self.assertEqual(caught.exception.code, 400)  # Home never had that service

        deleted = self._json("/api/form-profiles/delete", {"id": second["id"]})
        self.assertNotEqual(deleted["active"], second["id"])

    def test_a_bad_file_is_refused_and_nothing_is_created(self):
        before = len(self._json("/api/form-profiles")["profiles"])
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self._json("/api/profile/restore", raw=b'{"format": "other"}')
        self.assertEqual(caught.exception.code, 400)
        self.assertEqual(len(self._json("/api/form-profiles")["profiles"]), before)


if __name__ == "__main__":
    unittest.main()
