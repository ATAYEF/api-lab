"""One REST response as an Excel file: a list of records becomes one row each, anything else becomes one row."""

from __future__ import annotations

import io
import json
from typing import Any

from openpyxl import Workbook
from openpyxl.utils import get_column_letter

from backend import excel_io, rest_rules

MAX_ROWS = 100_000


def _find_list(value: Any, depth: int = 0) -> list[Any]:
    """The biggest list of objects in the first levels of a response, or an empty list."""
    if isinstance(value, list):
        return value if value and all(isinstance(item, dict) for item in value) else []
    best: list[Any] = []
    if isinstance(value, dict) and depth < 3:
        for item in value.values():
            candidate = _find_list(item, depth + 1)
            if len(candidate) > len(best):
                best = candidate
    return best


def _records(parsed: Any) -> list[Any]:
    """The records of a response: the root list, the biggest list of objects inside it, or the response itself."""
    if isinstance(parsed, list):
        return parsed
    return _find_list(parsed) or [parsed]


def build(text: str) -> bytes:
    """The workbook of a response body. A body that is not JSON is written as one text cell."""
    clean = (text or "").lstrip("\ufeff").strip()
    try:
        records = _records(json.loads(clean))[:MAX_ROWS]
        rows = [dict(rest_rules._flatten_json(item)) if isinstance(item, (dict, list)) else {"value": str(item)}
                for item in records]
        rows = [{(key or "value"): value for key, value in row.items()} for row in rows]
    except ValueError:
        rows = [{"response": clean}]
    columns: list[str] = []
    for row in rows:
        for key in row:
            if key not in columns:
                columns.append(key)
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Response"
    sheet.sheet_view.rightToLeft = True
    sheet.append(columns)
    for row in rows:
        sheet.append([excel_io._cell_text(str(row.get(name, ""))) for name in columns])
    for index, name in enumerate(columns, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = min(60, max(12, len(name) + 2))
    sheet.freeze_panes = "A2"
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()
