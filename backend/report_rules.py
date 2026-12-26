"""Pure texts for Bale messages: the daily summary and the failure and recovery alerts. No network or file access."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def daily_summary(local_now: datetime, summaries: list[dict[str, Any]]) -> str:
    lines = [f"گزارش روزانه‌ی سرویس‌ها - {local_now.strftime('%Y-%m-%d %H:%M')}"]
    if not summaries:
        lines.append("در ۲۴ ساعت گذشته تستی ثبت نشده است.")
        return "\n".join(lines)
    for item in summaries:
        avg = f"{item['avg_ms']} ms" if item["avg_ms"] is not None else "-"
        lines.append(
            f"• {item['title']} ({item['service']}): {item['total']} تست، "
            f"پایداری {item['stability']}٪، میانگین پاسخ {avg}، خرابی {item['failed']}"
        )
    failing = [item for item in summaries if item["failed"]]
    if failing:
        lines.append(f"سرویس‌های دارای خرابی: {len(failing)}")
    return "\n".join(lines)


def failure_alert(title: str, service: str, at: str, message: str) -> str:
    return f"⚠️ خرابی سرویس\n{service} - {title}\nزمان: {at}\nنتیجه: {message or 'بدون پیام'}"


def recovery_alert(title: str, service: str, at: str) -> str:
    return f"✅ بازیابی سرویس\n{service} - {title}\nزمان: {at}"


def describe_result(success: bool, problem: str | None, result_message: str, http_status: int | None) -> str:
    if problem:
        return f"خطای برنامه ({problem})"
    if success:
        return result_message or "موفق"
    return result_message or f"HTTP {http_status}"
