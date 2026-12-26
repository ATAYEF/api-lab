"""Test history: every test call of a saved method, with the inputs sent and the response received.

Kept in a local SQLite file (data\\history.db, in the data folder next to the program) with no time limit, as chosen by the user.
The password of the service is never stored here. The times are UTC ISO strings, so they compare as text.
"""

from __future__ import annotations

import json
import sqlite3
import threading
from contextlib import closing
from pathlib import Path
from typing import Any

_SCHEMA = """
CREATE TABLE IF NOT EXISTS runs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    at TEXT NOT NULL,
    endpoint TEXT NOT NULL,
    operation TEXT NOT NULL,
    title TEXT NOT NULL DEFAULT '',
    service TEXT NOT NULL DEFAULT '',
    source TEXT NOT NULL,
    inputs TEXT NOT NULL DEFAULT '{}',
    sent INTEGER NOT NULL DEFAULT 0,
    success INTEGER NOT NULL DEFAULT 0,
    http_status INTEGER,
    result_code TEXT NOT NULL DEFAULT '',
    result_message TEXT NOT NULL DEFAULT '',
    result_detail TEXT NOT NULL DEFAULT '',
    problem TEXT,
    duration_ms INTEGER NOT NULL DEFAULT 0,
    response TEXT NOT NULL DEFAULT '',
    kind TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS runs_at ON runs(at);
CREATE INDEX IF NOT EXISTS runs_method ON runs(endpoint, operation, at);
"""

_LIST_COLUMNS = (
    "id, at, endpoint, operation, title, service, source, sent, success, http_status, "
    "result_code, result_message, problem, duration_ms"
)


def _prepare(path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with closing(sqlite3.connect(path, timeout=10)) as db, db:
        db.executescript(_SCHEMA)
        try:  # an existing file gains the kind column; a fresh file already has it
            db.execute("ALTER TABLE runs ADD COLUMN kind TEXT NOT NULL DEFAULT ''")
        except sqlite3.OperationalError as error:
            if "duplicate column" not in str(error).lower():
                raise


# the dashboard and the Bale reports count a run as successful by its HTTP status alone, not by the answer inside
_HTTP_OK = "(IFNULL(http_status, 0) = 200)"


class HistoryStore:
    def __init__(self, path: Path) -> None:
        self._path = path
        self._lock = threading.Lock()
        _prepare(path)

    def use_path(self, path: Path) -> None:
        """Points the store at another database (the workspace of another profile); a new file gets its tables."""
        with self._lock:
            _prepare(path)
            self._path = path

    def add(self, record: dict[str, Any]) -> int:
        with self._lock, closing(sqlite3.connect(self._path, timeout=10)) as db, db:
            cursor = db.execute(
                "INSERT INTO runs (at, endpoint, operation, title, service, source, inputs, sent, success, "
                "http_status, result_code, result_message, result_detail, problem, duration_ms, response, kind) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (
                    record["at"], record["endpoint"], record["operation"], record.get("title", ""),
                    record.get("service", ""), record["source"], json.dumps(record.get("inputs", {}), ensure_ascii=False),
                    int(bool(record.get("sent"))), int(bool(record.get("success"))), record.get("http_status"),
                    record.get("result_code", ""), record.get("result_message", ""), record.get("result_detail", ""),
                    record.get("problem"), int(record.get("duration_ms", 0)), record.get("response", ""),
                    record.get("kind", ""),
                ),
            )
            return int(cursor.lastrowid)

    def last_response(self, endpoint: str, operation: str) -> str:
        """The response of the newest successful call of one method, or an empty text."""
        with self._lock, closing(sqlite3.connect(self._path, timeout=10)) as db:
            row = db.execute(
                "SELECT response FROM runs WHERE endpoint = ? AND operation = ? AND success = 1 AND response <> '' "
                "ORDER BY id DESC LIMIT 1", (endpoint, operation)).fetchone()
        return row[0] if row else ""

    def runs(
        self,
        start: str | None = None,
        end: str | None = None,
        endpoint: str | None = None,
        operation: str | None = None,
        limit: int = 200,
        kind: str | None = None,
    ) -> list[dict[str, Any]]:
        """Recent runs without the response body (the list is for tables; the body is fetched by id)."""
        where, args = _filters(start, end, endpoint, operation, kind)
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            rows = db.execute(
                f"SELECT {_LIST_COLUMNS} FROM runs {where} ORDER BY at DESC, id DESC LIMIT ?", (*args, limit)
            ).fetchall()
        return [_row_to_dict(row, _LIST_COLUMNS.split(", ")) for row in rows]

    def in_range(self, start: str | None, end: str | None, endpoint: str | None = None, kind: str | None = None) -> list[dict[str, Any]]:
        """Every run in the period, with the body left out. Used for the statistics."""
        where, args = _filters(start, end, endpoint, None, kind)
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            rows = db.execute(f"SELECT {_LIST_COLUMNS} FROM runs {where} ORDER BY at, id", args).fetchall()
        return [_row_to_dict(row, _LIST_COLUMNS.split(", ")) for row in rows]

    def run(self, run_id: int) -> dict[str, Any] | None:
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            row = db.execute("SELECT * FROM runs WHERE id = ?", (run_id,)).fetchone()
            names = [item[0] for item in db.execute("SELECT * FROM runs LIMIT 0").description]
        if row is None:
            return None
        data = _row_to_dict(row, names)
        data["inputs"] = json.loads(data.get("inputs") or "{}")
        return data

    def method_totals(self, start: str | None, end: str | None, endpoint: str | None = None, kind: str | None = None) -> list[dict[str, Any]]:
        """Per method, the figures the dashboard needs, computed by SQLite instead of loading every run."""
        where, args = _filters(start, end, endpoint, None, kind)
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            totals = db.execute(
                f"SELECT endpoint, operation, COUNT(*), SUM({_HTTP_OK}), SUM(sent), "
                f"MIN(CASE WHEN sent THEN duration_ms END), MAX(CASE WHEN sent THEN duration_ms END), "
                f"SUM(CASE WHEN sent THEN duration_ms ELSE 0 END) "
                f"FROM runs {where} GROUP BY endpoint, operation ORDER BY MIN(at), MIN(id)",
                args,
            ).fetchall()
            latest = db.execute(
                f"SELECT endpoint, operation, title, service, at, {_HTTP_OK} FROM runs WHERE id IN ("
                f"SELECT id FROM (SELECT id, ROW_NUMBER() OVER (PARTITION BY endpoint, operation "
                f"ORDER BY at DESC, id DESC) AS rn FROM runs {where}) WHERE rn = 1)",
                args,
            ).fetchall()
            failed_where = where + (" AND " if where else "WHERE ") + f"{_HTTP_OK} = 0"
            failures = db.execute(
                f"SELECT endpoint, operation, problem, sent, result_code, result_message, http_status "
                f"FROM runs {failed_where}",
                args,
            ).fetchall()
        last = {(row[0], row[1]): row for row in latest}
        failed: dict[tuple[str, str], list[dict[str, Any]]] = {}
        for endpoint_value, operation_value, problem, sent, code, message, status in failures:
            failed.setdefault((endpoint_value, operation_value), []).append({
                "problem": problem, "sent": bool(sent), "result_code": code,
                "result_message": message, "http_status": status,
            })
        result: list[dict[str, Any]] = []
        for endpoint_value, operation_value, count, ok, sent_count, low, high, sum_ms in totals:
            latest_row = last[(endpoint_value, operation_value)]
            result.append({
                "endpoint": endpoint_value,
                "operation": operation_value,
                "title": latest_row[2],
                "service": latest_row[3],
                "total": count,
                "success": ok or 0,
                "sent": sent_count or 0,
                "min_ms": low,
                "max_ms": high,
                "sum_ms": sum_ms or 0,
                "last_at": latest_row[4],
                "last_success": bool(latest_row[5]),
                "failures": failed.get((endpoint_value, operation_value), []),
            })
        return result

    def buckets(self, start: str | None, end: str | None, endpoint: str | None, daily: bool, kind: str | None = None) -> dict[str, dict[str, Any]]:
        """Totals per hour (or per day) for the chart, keyed by the UTC prefix of the time."""
        where, args = _filters(start, end, endpoint, None, kind)
        key_length = 10 if daily else 13
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            rows = db.execute(
                f"SELECT substr(at, 1, {key_length}), COUNT(*), SUM({_HTTP_OK}), SUM(sent), "
                f"SUM(CASE WHEN sent THEN duration_ms ELSE 0 END) FROM runs {where} GROUP BY 1",
                args,
            ).fetchall()
        return {key: {"total": count, "success": ok or 0, "sent": sent or 0, "sum_ms": sum_ms or 0}
                for key, count, ok, sent, sum_ms in rows}

    def code_counts(self, start: str | None, end: str | None, endpoint: str | None, step: int,
                    kind: str | None = None) -> list[tuple[int, str, int]]:
        """Calls per time slot of `step` seconds and per HTTP status, for the stacked chart. A call that got no
        status is a "timeout" or another "error"."""
        where, args = _filters(start, end, endpoint, None, kind)
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            return db.execute(
                "SELECT CAST(strftime('%s', at) AS INTEGER) / ? AS slot, CASE "
                "WHEN IFNULL(http_status, 0) > 0 THEN CAST(http_status AS TEXT) "
                "WHEN result_message LIKE '%timed out%' OR result_message LIKE '%timeout%' "
                "OR result_message LIKE '%مهلت%' THEN 'timeout' ELSE 'error' END AS code, COUNT(*) "
                f"FROM runs {where} GROUP BY 1, 2",
                [step, *args],
            ).fetchall()

    def last_status(self, endpoint: str, operation: str) -> str | None:
        """'ok' or 'fail' for the most recent run of this method, None when it was never run."""
        with closing(sqlite3.connect(self._path, timeout=10)) as db:
            row = db.execute(
                f"SELECT {_HTTP_OK} FROM runs WHERE endpoint = ? AND operation = ? ORDER BY at DESC, id DESC LIMIT 1",
                (endpoint, operation),
            ).fetchone()
        if row is None:
            return None
        return "ok" if row[0] else "fail"


def _filters(
    start: str | None,
    end: str | None,
    endpoint: str | None,
    operation: str | None,
    kind: str | None = None,
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    args: list[Any] = []
    if start:
        clauses.append("at >= ?")
        args.append(start)
    if end:
        clauses.append("at <= ?")
        args.append(end)
    if endpoint:
        clauses.append("endpoint = ?")
        args.append(endpoint)
    if operation:
        clauses.append("operation = ?")
        args.append(operation)
    if kind == "rest":
        clauses.append("kind = 'rest'")
    elif kind == "soap":  # rows written before the kind column exists count as SOAP
        clauses.append("kind <> 'rest'")
    return ("WHERE " + " AND ".join(clauses) if clauses else ""), args


def _row_to_dict(row: tuple[Any, ...], names: list[str]) -> dict[str, Any]:
    data = dict(zip(names, row))
    for key in ("sent", "success"):
        if key in data:
            data[key] = bool(data[key])
    if "success" in data:
        data["success"] = data.get("http_status") == 200
    return data
