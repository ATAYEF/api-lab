"""Import keeps services apart, a whole service can be deleted, and methods can be dragged to a new place."""

import json
import os
import shutil
import tempfile
import threading
import unittest
import urllib.error
import urllib.request
from pathlib import Path

from backend import settings, service_store, web_server
from backend.job_state import JobState
from backend.service_store import ServiceStore, ServiceStoreError, service_key

HOST = "https://gw.local"
DEFINITION = {"verb": "GET", "path": "/x", "base_url": HOST, "title": "t", "auth": {"type": "none"}}


def _item(group, operation, name=None, path="/x"):
    return {"endpoint": service_key(HOST, group), "service_name": name or group, "operation": operation,
            "definition": {**DEFINITION, "path": path, "title": operation}}


class ImportKeepsServicesApartTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = ServiceStore(Path(self._dir.name) / "services.json")

    def tearDown(self):
        self._dir.cleanup()

    def names(self):
        return [(s["name"], [m["operation"] for m in s["methods"]]) for s in self.store.services("rest")]

    def test_two_groups_on_one_host_are_two_services(self):
        self.store.import_rest_methods([_item("A", "GET_a"), _item("B", "GET_b"), _item("A", "GET_c")])
        self.assertEqual(self.names(), [("A", ["GET_a", "GET_c"]), ("B", ["GET_b"])])

    def test_a_new_import_does_not_touch_the_services_already_there(self):
        self.store.import_rest_methods([_item("Old", "GET_old")])
        self.store.rename(service_key(HOST, "Old"), "my name")
        self.store.import_rest_methods([_item("Old", "GET_old", name="from file"), _item("New", "GET_new")])
        self.assertEqual(self.names(), [("New", ["GET_new"]), ("my name", ["GET_old"])])

    def test_importing_the_same_file_again_adds_nothing(self):
        items = [_item("A", "GET_a"), _item("A", "GET_b")]
        self.store.import_rest_methods(items)
        self.store.import_rest_methods(items)
        self.assertEqual(self.names(), [("A", ["GET_a", "GET_b"])])

    def test_service_limit_is_reported_not_silent(self):
        items = [_item(f"S{i}", "GET_a") for i in range(service_store.MAX_SERVICES + 3)]
        outcome = self.store.import_rest_methods(items)
        self.assertEqual(outcome["skipped_services"], 3)
        self.assertEqual(len(self.store.services("rest")), service_store.MAX_SERVICES)

    def test_a_saved_call_keeps_the_place_of_its_method(self):
        endpoint = "https://svc.local/s.asmx"
        for operation in ("A", "B", "C"):
            self.store.remember_call(endpoint=endpoint, settings={}, operation=operation, title=operation,
                                     profile_id="p", mode="manual", values={}, rows=None, run=None)
        self.store.move_method(endpoint, "A", endpoint, 0)
        self.store.remember_call(endpoint=endpoint, settings={}, operation="C", title="C", profile_id="p",
                                 mode="manual", values={"x": "1"}, rows=None, run=None)
        self.assertEqual([m["operation"] for m in self.store.services()[0]["methods"]], ["A", "C", "B"])


class DeleteAndMoveTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = ServiceStore(Path(self._dir.name) / "services.json")
        self.store.import_rest_methods([_item("A", "GET_1"), _item("A", "GET_2"), _item("A", "GET_3"),
                                        _item("B", "GET_1", path="rel"), _item("B", "GET_9")])
        self.a, self.b = service_key(HOST, "A"), service_key(HOST, "B")

    def tearDown(self):
        self._dir.cleanup()

    def ops(self, endpoint):
        record = self.store.record(endpoint)
        return [m["operation"] for m in record["methods"]]

    def test_whole_service_is_removed(self):
        self.assertTrue(self.store.remove_service(self.a))
        self.assertEqual([s["name"] for s in self.store.services("rest")], ["B"])
        self.assertFalse(self.store.remove_service(self.a))

    def test_reorder_inside_one_service(self):
        self.store.move_method(self.a, "GET_3", self.a, 0)
        self.assertEqual(self.ops(self.a), ["GET_3", "GET_1", "GET_2"])
        self.store.move_method(self.a, "GET_3", self.a, 99)
        self.assertEqual(self.ops(self.a), ["GET_1", "GET_2", "GET_3"])

    def test_place_can_be_given_as_the_method_to_go_before(self):
        self.store.move_method(self.a, "GET_1", self.a, before="GET_3")
        self.assertEqual(self.ops(self.a), ["GET_2", "GET_1", "GET_3"])
        self.store.move_method(self.a, "GET_2", self.a, before="")  # no name: the end
        self.assertEqual(self.ops(self.a), ["GET_1", "GET_3", "GET_2"])

    def test_rest_method_moves_to_another_service_and_keeps_its_address(self):
        new_name = self.store.move_method(self.b, "GET_1", self.a, 1)
        self.assertEqual(new_name, "GET_1_2")  # the name was taken in the target
        self.assertEqual(self.ops(self.a), ["GET_1", "GET_1_2", "GET_2", "GET_3"])
        self.assertEqual(self.ops(self.b), ["GET_9"])
        moved = next(m for m in self.store.record(self.a)["methods"] if m["operation"] == "GET_1_2")
        self.assertEqual(moved["base_url"], HOST)

    def test_relative_path_without_address_gets_the_old_service_address(self):
        record_path = self.store.record(self.b)
        self.assertTrue(record_path)
        self.store.save_rest(self.b, "REL", {"verb": "GET", "path": "/rel", "auth": {"type": "none"}, "title": "rel"})
        self.store.move_method(self.b, "REL", self.a, 0)
        moved = self.store.record(self.a)["methods"][0]
        self.assertEqual(moved["base_url"], HOST)

    def test_soap_method_cannot_leave_its_service(self):
        soap = "https://svc.local/s.asmx"
        self.store.remember_call(endpoint=soap, settings={}, operation="Op", title="Op", profile_id="p",
                                 mode="manual", values={}, rows=None, run=None)
        with self.assertRaises(ServiceStoreError) as caught:
            self.store.move_method(soap, "Op", self.a, 0)
        self.assertEqual(caught.exception.code, "move_soap_other_service")
        self.assertEqual(self.store.move_method(soap, "Op", soap, 0), "Op")

    def test_unknown_service_or_method_is_refused(self):
        with self.assertRaises(ServiceStoreError):
            self.store.move_method(self.a, "GET_1", "https://nowhere", 0)
        with self.assertRaises(ServiceStoreError):
            self.store.move_method(self.a, "Nope", self.a, 0)


class ReferencesFollowTests(unittest.TestCase):
    def test_groups_and_schedules_follow_a_moved_method(self):
        from backend import group_store, schedule_store
        with tempfile.TemporaryDirectory() as folder:
            groups = group_store.GroupStore(Path(folder) / "groups.json")
            groups.save("", "منتخب", [{"endpoint": "https://a.local#x", "operation": "Op"}])
            groups.move_method("https://a.local#x", "Op", "https://a.local#y", "Op_2")
            self.assertEqual(groups.groups()[0]["items"], [{"endpoint": "https://a.local#y", "operation": "Op_2"}])
            schedules = schedule_store.ScheduleStore(Path(folder) / "schedules.json")
            schedules.save("", "s", 5, [{"endpoint": "https://a.local#x", "operation": "Op"}], True, lambda *_: True, "now")
            schedules.move_method("https://a.local#x", "Op", "https://a.local#y", "Op_2")
            self.assertEqual(schedules.load()[0]["methods"], [{"endpoint": "https://a.local#y", "operation": "Op_2"}])


class EndpointTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.mkdtemp(prefix="apilab-move-")
        os.environ["QUOTABATCH_DATA_DIR"] = cls.tmp
        cls.server = web_server.create_server(JobState(), port=0)
        cls.port = cls.server.server_address[1]
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        del os.environ["QUOTABATCH_DATA_DIR"]
        shutil.rmtree(cls.tmp, ignore_errors=True)

    def _call(self, path, payload):
        request = urllib.request.Request(
            f"http://127.0.0.1:{self.port}{path}", data=json.dumps(payload).encode("utf-8"), method="POST",
            headers={"Host": f"127.0.0.1:{self.port}"},
        )
        with urllib.request.urlopen(request, timeout=10) as response:
            return json.loads(response.read().decode("utf-8"))

    def _collection(self):
        def request(name, path):
            return {"name": name, "request": {"method": "GET", "url": f"http://127.0.0.1:1/{path}"}}
        return {
            "info": {"name": "Gateway", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [
                {"name": "مجوزها", "item": [request("one", "p/1"), request("same path", "p/1"), request("two", "p/2")]},
                {"name": "AsnafGW", "item": [request("token", "t")]},
            ],
        }

    def test_import_move_and_delete_through_the_api(self):
        data = self._call("/api/rest/import/postman", {"text": json.dumps(self._collection())})
        names = {s["name"]: s for s in data["services"]}
        self.assertEqual(set(names), {"مجوزها", "AsnafGW"})
        self.assertEqual([m["title"] for m in names["مجوزها"]["methods"]], ["one", "same path", "two"])
        permits, gateway = names["مجوزها"], names["AsnafGW"]

        # a second import of another collection on the same host does not mix with the first one
        again = self._call("/api/rest/import/postman", {"text": json.dumps(self._collection())})
        self.assertEqual(len(again["services"]), 2)

        method = permits["methods"][0]
        moved = self._call("/api/services/method/move", {
            "endpoint": permits["endpoint"], "operation": method["operation"],
            "target_endpoint": gateway["endpoint"], "index": 0})
        rest = {s["name"]: s for s in moved["rest_services"]}
        self.assertEqual(rest["AsnafGW"]["methods"][0]["title"], "one")
        self.assertEqual(len(rest["مجوزها"]["methods"]), 2)

        gone = self._call("/api/services/delete", {"endpoint": gateway["endpoint"]})
        self.assertEqual([s["name"] for s in gone["rest_services"]], ["مجوزها"])
        with self.assertRaises(urllib.error.HTTPError) as caught:
            self._call("/api/services/delete", {"endpoint": gateway["endpoint"]})
        self.assertEqual(caught.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
