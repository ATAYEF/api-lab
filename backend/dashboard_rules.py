"""Pure statistics for the dashboard: per method (stability, count, min/max/average response time, errors) and the
series for the chart. The rows come from HistoryStore.in_range; nothing here reads a file or the network.
"""

from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta
from typing import Any


def _parse(value: str) -> datetime:
    return datetime.fromisoformat(value)


def summarize(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One entry per method, in the order of their first appearance in the period."""
    groups: dict[tuple[str, str], list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault((row["endpoint"], row["operation"]), []).append(row)

    summary: list[dict[str, Any]] = []
    for (endpoint, operation), items in groups.items():
        total = len(items)
        ok = sum(1 for item in items if item["success"])
        sent = [item for item in items if item["sent"]]
        durations = [item["duration_ms"] for item in sent if item["duration_ms"] is not None]
        latest = items[-1]
        errors = Counter(_error_text(item) for item in items if not item["success"])
        summary.append({
            "endpoint": endpoint,
            "operation": operation,
            "title": latest.get("title") or operation,
            "service": latest.get("service") or "",
            "total": total,
            "success": ok,
            "failed": total - ok,
            "stability": round(ok * 100 / total, 1) if total else 0.0,
            "min_ms": min(durations) if durations else None,
            "max_ms": max(durations) if durations else None,
            "avg_ms": round(sum(durations) / len(durations)) if durations else None,
            "last_at": latest["at"],
            "last_success": latest["success"],
            "errors": [{"text": text, "count": count} for text, count in errors.most_common(5)],
        })
    return summary


def series(rows: list[dict[str, Any]], start: datetime, end: datetime) -> list[dict[str, Any]]:
    """Buckets for the chart: hours for periods up to three days, otherwise days."""
    hourly = (end - start) <= timedelta(days=3)
    step = timedelta(hours=1) if hourly else timedelta(days=1)
    buckets: dict[datetime, list[dict[str, Any]]] = {}
    for row in rows:
        moment = _parse(row["at"])
        key = moment.replace(minute=0, second=0, microsecond=0) if hourly else moment.replace(hour=0, minute=0, second=0, microsecond=0)
        buckets.setdefault(key, []).append(row)

    result: list[dict[str, Any]] = []
    cursor = start.replace(minute=0, second=0, microsecond=0) if hourly else start.replace(hour=0, minute=0, second=0, microsecond=0)
    while cursor <= end:
        items = buckets.get(cursor, [])
        durations = [item["duration_ms"] for item in items if item["sent"]]
        result.append({
            "at": cursor.isoformat(),
            "total": len(items),
            "success": sum(1 for item in items if item["success"]),
            "avg_ms": round(sum(durations) / len(durations)) if durations else None,
        })
        cursor += step
    return result


def methods_from_totals(totals: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The same entries as summarize(), built from the figures SQLite computed (see HistoryStore.method_totals)."""
    summary: list[dict[str, Any]] = []
    for item in totals:
        total = item["total"]
        ok = item["success"]
        sent = item["sent"]
        errors = Counter(_error_text(failure) for failure in item["failures"])
        summary.append({
            "endpoint": item["endpoint"],
            "operation": item["operation"],
            "title": item["title"] or item["operation"],
            "service": item["service"] or "",
            "total": total,
            "success": ok,
            "failed": total - ok,
            "stability": round(ok * 100 / total, 1) if total else 0.0,
            "min_ms": item["min_ms"] if sent else None,
            "max_ms": item["max_ms"] if sent else None,
            "avg_ms": round(item["sum_ms"] / sent) if sent else None,
            "last_at": item["last_at"],
            "last_success": item["last_success"],
            "errors": [{"text": text, "count": count} for text, count in errors.most_common(5)],
        })
    return summary


def series_from_buckets(buckets: dict[str, dict[str, Any]], start: datetime, end: datetime) -> list[dict[str, Any]]:
    """The same chart series as series(), built from totals per hour or per day."""
    hourly = (end - start) <= timedelta(days=3)
    step = timedelta(hours=1) if hourly else timedelta(days=1)
    cursor = start.replace(minute=0, second=0, microsecond=0) if hourly else start.replace(hour=0, minute=0, second=0, microsecond=0)
    result: list[dict[str, Any]] = []
    while cursor <= end:
        key = cursor.strftime("%Y-%m-%dT%H") if hourly else cursor.strftime("%Y-%m-%d")
        item = buckets.get(key)
        if item is None:
            total = success = 0
            avg_ms = None
        else:
            total, success = item["total"], item["success"]
            avg_ms = round(item["sum_ms"] / item["sent"]) if item["sent"] else None
        result.append({"at": cursor.isoformat(), "total": total, "success": success, "avg_ms": avg_ms})
        cursor += step
    return result


def _error_text(item: dict[str, Any]) -> str:
    if item.get("problem"):
        return f"خطای برنامه: {item['problem']}"
    if not item.get("sent"):
        return "ارسال نشد"
    code = item.get("result_code") or ""
    message = item.get("result_message") or ""
    if code:
        return f"کد {code}: {message}".rstrip(": ")
    if message:
        return message
    return f"HTTP {item.get('http_status')}"
