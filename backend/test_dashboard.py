import json
import tempfile
import threading
import unittest
from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from backend import bale_client, dashboard_rules, report_rules
from backend.bale_store import BaleSettingsError, BaleStore
from backend.history_store import HistoryStore
from backend.profile_rules import parse_profile
from backend.schedule_store import ScheduleError, ScheduleStore
from backend.scheduler import Scheduler
from backend.test_runner import TestJob, TestRunner

ENDPOINT = "http://svc.local/s.asmx"


def profile():
    return parse_profile({
        "id": "p", "title": "Get", "operation": "Get", "endpoint": ENDPOINT, "service": "سرویس",
        "soap_version": "1.1", "namespace": "http://tempuri.org/", "soap_action": "", "auth": {"type": "none"},
        "credentials": {"username_label": "u", "password_label": "p"}, "run_settings": [],
        "columns": [{"name": "code", "type": "text", "required": True, "unique": False}],
        "body": [{"element": "code", "source": "column", "ref": "code"}],
        "result": {"code_element": "Code", "success_value": "0", "message_element": "Msg", "detail_element": ""},
    })


class Fake:
    fail = False

    def __init__(self, url, timeout):
        pass

    def post(self, envelope, headers):
        if Fake.fail:
            return 500, "<E><B><R><Code>9</Code><Msg>down</Msg></R></B></E>"
        return 200, "<E><B><R><Code>0</Code><Msg>ok</Msg></R></B></E>"


def job(inputs=None):
    return TestJob(ENDPOINT, "Get", "استعلام", "سرویس", profile(), inputs or {"code": "1"}, "u", "pw", {}, {}, 5)


class DashboardRulesTests(unittest.TestCase):
    def rows(self):
        base = datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)
        out = []
        for index, (success, duration) in enumerate([(True, 100), (True, 300), (False, 900), (True, None)]):
            out.append({
                "at": (base + timedelta(minutes=index * 20)).isoformat(timespec="seconds"),
                "endpoint": ENDPOINT, "operation": "Get", "title": "استعلام", "service": "سرویس",
                "sent": True, "success": success, "duration_ms": duration or 0, "problem": None,
                "result_code": "" if success else "9", "result_message": "" if success else "down",
                "http_status": 200,
            })
        return out

    def test_stability_and_speed_per_method(self):
        item = dashboard_rules.summarize(self.rows())[0]
        self.assertEqual((item["total"], item["success"], item["failed"]), (4, 3, 1))
        self.assertEqual(item["stability"], 75.0)
        self.assertEqual((item["min_ms"], item["max_ms"], item["avg_ms"]), (0, 900, 325))
        self.assertEqual(item["errors"], [{"text": "کد 9: down", "count": 1}])

    def test_error_text_without_code_has_no_stray_colon(self):
        text = dashboard_rules._error_text({"sent": True, "problem": None, "result_code": "", "result_message": "denied"})
        self.assertEqual(text, "denied")

    def test_series_buckets_by_hour_for_short_periods(self):
        start = datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)
        buckets = dashboard_rules.series(self.rows(), start, start + timedelta(hours=2))
        self.assertEqual(len(buckets), 3)
        self.assertEqual(sum(bucket["total"] for bucket in buckets), 4)


class HistoryTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = HistoryStore(Path(self._dir.name) / "history.db")

    def tearDown(self):
        self._dir.cleanup()

    def test_inputs_and_response_are_kept_in_full(self):
        run_id = self.store.add({"at": "2026-11-15T10:00:00+00:00", "endpoint": ENDPOINT, "operation": "Get",
                                 "source": "test", "inputs": {"code": "0012345678"}, "sent": True, "success": True,
                                 "response": "{\"Code\": \"0\"}", "duration_ms": 12})
        full = self.store.run(run_id)
        self.assertEqual(full["inputs"], {"code": "0012345678"})  # not masked, as chosen
        self.assertEqual(full["response"], "{\"Code\": \"0\"}")
        self.assertNotIn("response", self.store.runs()[0])  # the list does not carry the body

    def test_period_filter(self):
        for day in ("2026-11-01", "2026-11-15"):
            self.store.add({"at": f"{day}T10:00:00+00:00", "endpoint": ENDPOINT, "operation": "Get", "source": "test"})
        rows = self.store.in_range("2026-11-10T00:00:00+00:00", "2026-11-16T00:00:00+00:00")
        self.assertEqual(len(rows), 1)


class ScheduleStoreTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = ScheduleStore(Path(self._dir.name) / "schedules.json")
        self.now = "2026-11-15T10:00:00+00:00"

    def tearDown(self):
        self._dir.cleanup()

    def test_only_read_only_methods_can_be_scheduled(self):
        methods = [{"endpoint": ENDPOINT, "operation": "Set"}]
        with self.assertRaises(ScheduleError) as raised:
            self.store.save("", "x", 15, methods, True, lambda e, o: False, self.now)
        self.assertEqual(raised.exception.code, "schedule_not_read_only")
        self.store.save("", "x", 15, methods, True, lambda e, o: True, self.now)
        self.assertEqual(len(self.store.load()), 1)

    def test_interval_must_be_offered(self):
        with self.assertRaises(ScheduleError):
            self.store.save("", "x", 7, [{"endpoint": ENDPOINT, "operation": "Get"}], True, lambda e, o: True, self.now)

    def test_new_enabled_schedule_is_due_now(self):
        entries = self.store.save("", "x", 60, [{"endpoint": ENDPOINT, "operation": "Get"}], True, lambda e, o: True, self.now)
        self.assertEqual(entries[0]["next_run_at"], self.now)


class BaleSettingsTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = BaleStore(Path(self._dir.name) / "bale.json")

    def tearDown(self):
        self._dir.cleanup()

    def test_token_is_kept_when_left_empty_and_masked_in_view(self):
        self.store.save("123:TOKEN-ABCD", "111, 222\n111", "08:30")
        self.store.save("", ["333"], "09:00")
        view = self.store.view()
        self.assertTrue(view["token_set"])
        self.assertEqual(view["token_hint"], "••••ABCD")
        self.assertEqual(self.store.load()["token"], "123:TOKEN-ABCD")
        self.assertEqual(view["recipients"], ["333"])

    def test_invalid_values_are_refused(self):
        with self.assertRaises(BaleSettingsError):
            self.store.save("", "abc", "08:00")
        with self.assertRaises(BaleSettingsError):
            self.store.save("", "1", "25:00")


class BaleClientTests(unittest.TestCase):
    def test_message_is_posted_to_the_bot_endpoint(self):
        received = {}

        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                size = int(self.headers.get("Content-Length", 0))
                received["path"] = self.path
                received["body"] = json.loads(self.rfile.read(size).decode("utf-8"))
                data = b'{"ok": true}'
                self.send_response(200); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

            def log_message(self, *a):
                pass

        server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        bale_client.send_text("1:TOK", "111", "سلام", base_url=base)
        server.shutdown()
        self.assertEqual(received["path"], "/bot1:TOK/sendMessage")
        self.assertEqual(received["body"], {"chat_id": "111", "text": "سلام"})

    def test_rejection_raises(self):
        class H(BaseHTTPRequestHandler):
            def do_POST(self):
                data = b'{"ok": false}'
                self.send_response(401); self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)

            def log_message(self, *a):
                pass

        server = HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        with self.assertRaises(bale_client.BaleError):
            bale_client.send_text("1:TOK", "111", "x", base_url=f"http://127.0.0.1:{server.server_address[1]}")
        server.shutdown()


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        root = Path(self._dir.name)
        self.history = HistoryStore(root / "h.db")
        self.schedules = ScheduleStore(root / "s.json")
        self.bale = BaleStore(root / "b.json")
        self.runner = TestRunner(self.history, client_factory=Fake)
        self.clock = datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)
        self.sent = []
        self.scheduler = Scheduler(
            self.schedules, self.runner, self.bale, self.history,
            build_job=lambda endpoint, operation: job(),
            is_read_only=lambda endpoint, operation: True,
            now=lambda: self.clock,
            send=lambda token, chat, text: self.sent.append((chat, text)),
        )

    def tearDown(self):
        self._dir.cleanup()

    def add_schedule(self, interval=15):
        self.schedules.save("", "هر ۱۵ دقیقه", interval, [{"endpoint": ENDPOINT, "operation": "Get"}], True,
                            lambda e, o: True, self.clock.isoformat(timespec="seconds"))

    def test_due_schedule_runs_and_moves_to_next_time(self):
        self.add_schedule(15)
        self.scheduler.tick()
        self.assertEqual(len(self.history.in_range(None, None)), 1)
        schedule = self.schedules.load()[0]
        self.assertEqual(schedule["next_run_at"], "2026-11-15T10:15:00+00:00")
        self.scheduler.tick()  # not due yet
        self.assertEqual(len(self.history.in_range(None, None)), 1)

    def test_failure_alert_only_on_change_and_recovery_message(self):
        self.bale.save("1:TOK", "111", "23:59")  # the daily summary is not due at 10:00
        self.add_schedule(5)
        Fake.fail = True
        self.scheduler.tick()
        self.assertEqual(len(self.sent), 1)
        self.assertIn("خرابی سرویس", self.sent[0][1])
        self.clock += timedelta(minutes=6)
        self.scheduler.tick()
        self.assertEqual(len(self.sent), 1)  # still failing: no repeated alert
        Fake.fail = False
        self.clock += timedelta(minutes=6)
        self.scheduler.tick()
        self.assertIn("بازیابی سرویس", self.sent[-1][1])

    def test_daily_summary_sent_once_per_day(self):
        self.bale.save("1:TOK", "111", "09:00")
        self.clock = datetime(2026, 11, 15, 10, 0, tzinfo=timezone.utc)
        self.scheduler.tick()
        self.scheduler.tick()
        summaries = [text for _, text in self.sent if "گزارش روزانه" in text]
        self.assertEqual(len(summaries), 1)

    def test_nothing_is_sent_without_token_or_recipients(self):
        self.add_schedule(5)
        Fake.fail = True
        self.scheduler.tick()
        self.assertEqual(self.sent, [])
        Fake.fail = False


if __name__ == "__main__":
    unittest.main()
