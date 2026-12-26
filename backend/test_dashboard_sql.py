import random
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path

from backend import dashboard_rules as rules
from backend.history_store import HistoryStore


class SqlMatchesPythonTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.store = HistoryStore(Path(self._dir.name) / "h.db")
        random.seed(7)
        base = datetime(2026, 11, 1, tzinfo=timezone.utc)
        for index in range(600):
            moment = base + timedelta(minutes=index * 37)
            sent = random.random() > 0.1
            success = sent and random.random() > 0.2
            self.store.add({
                "at": moment.isoformat(timespec="seconds"),
                "endpoint": f"https://svc{index % 3}.local/s",
                "operation": f"Op{index % 4}",
                "title": f"Op{index % 4}",
                "service": f"S{index % 3}",
                "source": "test",
                "sent": sent,
                "success": success,
                "http_status": 200 if sent else None,
                "result_code": random.choice(["", "0", "5", "9"]) if sent else "",
                "result_message": random.choice(["", "denied", "down"]),
                "problem": None if sent else random.choice(["connection", "invalid_settings"]),
                "duration_ms": random.randint(0, 900) if sent else 0,
            })
        self.start = base
        self.end = base + timedelta(minutes=37 * 600)

    def tearDown(self):
        self._dir.cleanup()

    def test_method_figures_are_the_same(self):
        by_python = {(m["endpoint"], m["operation"]): m for m in
                     rules.summarize(self.store.in_range(self.start.isoformat(), self.end.isoformat()))}
        by_sql = {(m["endpoint"], m["operation"]): m for m in
                  rules.methods_from_totals(self.store.method_totals(self.start.isoformat(), self.end.isoformat()))}
        self.assertEqual(set(by_python), set(by_sql))
        for key in by_python:
            left, right = by_python[key], by_sql[key]
            for field in ("total", "success", "failed", "stability", "min_ms", "max_ms", "avg_ms", "last_at", "last_success"):
                self.assertEqual(left[field], right[field], (key, field))
            self.assertEqual(sorted((e["text"], e["count"]) for e in left["errors"]),
                             sorted((e["text"], e["count"]) for e in right["errors"]), key)

    def test_chart_series_are_the_same_for_hours_and_days(self):
        for end in (self.start + timedelta(hours=20), self.end):  # hourly, then daily
            rows = self.store.in_range(self.start.isoformat(), end.isoformat())  # the same period as the dashboard
            by_python = rules.series(rows, self.start, end)
            daily = (end - self.start) > timedelta(days=3)
            by_sql = rules.series_from_buckets(
                self.store.buckets(self.start.isoformat(), end.isoformat(), None, daily=daily), self.start, end)
            self.assertEqual(by_python, by_sql)


if __name__ == "__main__":
    unittest.main()
