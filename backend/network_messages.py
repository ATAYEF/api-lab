"""Plain Persian sentences for network errors: what happened and what to do. The raw English error text stays out of
what the person reads; known causes get a clear sentence, anything else gets a general one."""

from __future__ import annotations

_RULES: tuple[tuple[tuple[str, ...], str], ...] = (
    (("name or service not known", "nodename nor servname", "getaddrinfo failed", "no address associated"),
     "نشانی سرویس پیدا نشد. نام دامنه را بررسی کنید و از اتصال اینترنت مطمئن شوید."),
    (("timed out", "timeout"),
     "سرویس در مهلت تعیین‌شده پاسخ نداد. مهلت انتظار را در تنظیمات بالاتر ببرید یا بعداً دوباره تلاش کنید."),
    (("connection refused",),
     "سرویس اتصال را رد کرد. آدرس و شماره‌ی پورت را بررسی کنید."),
    (("certificate", "ssl"),
     "گواهی امنیتی سرویس معتبر نیست. این مشکل از سمت سرویس است."),
    (("remote end closed", "connection reset", "remotedisconnected", "broken pipe"),
     "سرویس اتصال را ناگهان بست. دوباره تلاش کنید."),
)

DEFAULT = "ارتباط با سرویس برقرار نشد. اتصال اینترنت و آدرس سرویس را بررسی کنید."


def explain(error: object) -> str:
    text = str(error).lower()
    for patterns, sentence in _RULES:
        if any(pattern in text for pattern in patterns):
            return sentence
    return DEFAULT
