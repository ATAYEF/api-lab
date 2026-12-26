"""The reference components that several parts of the program share."""

import re
import tempfile
import unittest
from pathlib import Path

from backend import clock, rest_rules, secret_names
from backend.job_state import BatchJob, BusyError, FINISHED, NotLoadedError
from backend.json_file import JsonFileStore
from backend.models import InputRow, not_sent_result, row_result
from backend.xml_names import local_name


class JsonFileStoreTests(unittest.TestCase):
    def test_a_damaged_file_is_moved_aside_and_the_store_starts_empty(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "data.json"
            path.write_text("{ not json", encoding="utf-8")
            store = JsonFileStore(path)
            self.assertIsNone(store._load_json())
            self.assertTrue((Path(folder) / "data.damaged.json").exists())
            store._write_json({"a": 1})
            self.assertEqual(store._load_json(), {"a": 1})

    def test_use_path_points_the_store_at_another_file(self):
        with tempfile.TemporaryDirectory() as folder:
            first, second = Path(folder) / "a.json", Path(folder) / "sub" / "b.json"
            store = JsonFileStore(first)
            store._write_json([1])
            store.use_path(second)
            self.assertIsNone(store._load_json())
            store._write_json([2])
            store.use_path(first)
            self.assertEqual(store._load_json(), [1])


class SmallHelpersTests(unittest.TestCase):
    def test_local_name_cuts_a_namespace_or_a_prefix(self):
        self.assertEqual(local_name("{http://x}Foo"), "Foo")
        self.assertEqual(local_name("tns:Foo"), "Foo")
        self.assertEqual(local_name("Foo"), "Foo")

    def test_secret_names(self):
        self.assertTrue(secret_names.is_sensitive_name("Authorization"))
        self.assertTrue(secret_names.is_sensitive_name("X-Api-Key"))
        self.assertFalse(secret_names.is_sensitive_name("Accept"))
        self.assertTrue(secret_names.is_secret_key("Password"))
        self.assertEqual(secret_names.AUTH_SECRET_FIELDS, ("password", "token", "header_value"))

    def test_the_three_time_formats(self):
        self.assertRegex(clock.utc_now(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d\+00:00$")
        self.assertRegex(clock.local_now(), r"^\d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        self.assertRegex(clock.local_now_iso(), r"^\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d$")

    def test_operation_names_of_imported_requests(self):
        self.assertEqual(rest_rules.operation_name("get", "/users/{id}/orders"), "GET_users_id_orders")
        self.assertEqual(rest_rules.operation_name("POST", "/v1/things:batchGet"), "POST_v1_thingsbatchGet")
        self.assertEqual(rest_rules.operation_name("GET", "/"), "GET_root")
        self.assertLessEqual(len(rest_rules.operation_name("GET", "/" + "a" * 200)), 80)


class RowResultTests(unittest.TestCase):
    def test_the_column_of_a_rows_own_problem_goes_with_its_result(self):
        row = InputRow(line=3, values={"A": "x"}, problem="invalid_value", problem_column="A")
        self.assertEqual(not_sent_result(row, "invalid_value").problem_column, "A")
        self.assertIsNone(not_sent_result(row, "stopped").problem_column)  # another reason: not that column's fault
        self.assertTrue(row_result(row, sent=True, success=True).success)


class BatchJobTests(unittest.TestCase):
    def test_start_needs_rows_and_a_finished_job_reports_it(self):
        job = BatchJob()
        with self.assertRaises(NotLoadedError):
            job.start(lambda rows: None)
        with job._lock:
            job._take_rows([InputRow(line=1, values={})])
        seen = []
        job.start(lambda rows: seen.append(len(rows)))
        job.join(5)
        self.assertEqual(seen, [1])
        self.assertEqual(job._progress()["status"], FINISHED)

    def test_a_running_job_cannot_be_replaced(self):
        import threading
        release = threading.Event()
        job = BatchJob()
        with job._lock:
            job._take_rows([InputRow(line=1, values={})])
        job.start(lambda rows: release.wait(5))
        with self.assertRaises(BusyError):
            with job._lock:
                job._take_rows([])
        release.set()
        job.join(5)


if __name__ == "__main__":
    unittest.main()
