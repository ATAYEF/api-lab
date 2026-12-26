"""Adapter for .xlsx files: reads the uploaded sheet and writes the result workbook."""

from __future__ import annotations

import io
from collections.abc import Sequence

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font
from openpyxl.utils import get_column_letter

from backend import messages
from backend.models import RowResult

_MAX_CELL_CHARS = 32767  # Excel refuses longer cell text, so a longer response body is cut
_CUT_MARK = " …[کوتاه شد]"


def read_sheet(file_bytes: bytes) -> tuple[tuple[object, ...], list[tuple[int, tuple[object, ...]]]]:
    """Return (header, [(excel_line_number, cells), ...]) for the first sheet. Line 1 is the header."""
    workbook = load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    try:
        rows = workbook.worksheets[0].iter_rows(values_only=True)
        header = tuple(next(rows, ()))
        numbered = [(line, tuple(values)) for line, values in enumerate(rows, start=2)]
    finally:
        workbook.close()
    return header, numbered


def write_template(column_names: Sequence[str]) -> bytes:
    """An empty workbook whose first row has the method's field names, ready to be filled in."""
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Input"
    sheet.sheet_view.rightToLeft = True
    sheet.append(list(column_names))
    for index, name in enumerate(column_names, start=1):
        sheet.column_dimensions[get_column_letter(index)].width = max(14, len(name) + 4)
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def write_soap_results(results: Sequence[RowResult]) -> bytes:
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Results"
    sheet.sheet_view.rightToLeft = True
    sheet.append(["Line", "SentAt", "MethodName", "HTTPStatus", "مدت زمان پاسخگویی (میلی‌ثانیه)",
                  "InputFields", "ResponseBody"])
    for result in results:
        sheet.append([
            result.line,
            _safe_text(result.sent_at),
            _safe_text(result.method),
            result.http_status,
            result.duration_ms if result.sent else None,
            _safe_text("; ".join(f"{name}: {value}" for name, value in result.inputs)),
            _cell_text(result.payload),
        ])
    sheet.column_dimensions["E"].width = 34
    for row in sheet.iter_rows():
        for cell in row:
            cell.font = Font(name="Tahoma")
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def write_results(results: Sequence[RowResult], column_names: Sequence[str]) -> bytes:
    """One row per line: the file's values, when and what was called, what was sent and returned, and the
    output fields of each response as their own columns (the union over all rows, in order of appearance)."""
    output_names = _output_names(results)
    headers = [
        "Line",
        *column_names,
        "Sent",
        "SentAt",
        "MethodName",
        "Success",
        "HTTPStatus",
        "ResultCode",
        "ResultMessage",
        "ResultDetail",
        "Note",
        "InputFields",
        *[f"خروجی: {name}" for name in output_names],
        "RequestSent",
        "ResponseBody",
    ]
    workbook = Workbook()
    sheet = workbook.active
    sheet.title = "Results"
    sheet.sheet_view.rightToLeft = True
    sheet.append(headers)
    for result in results:
        outputs = _joined_outputs(result)
        sheet.append([
            result.line,
            *[_safe_text(result.values.get(name, "")) for name in column_names],
            "بله" if result.sent else "خیر",
            _safe_text(result.sent_at),
            _safe_text(result.method),
            _success_label(result),
            result.http_status,
            _safe_text(result.result_code),
            _safe_text(result.result_message),
            _safe_text(result.result_detail),
            _safe_text(messages.result_note(result.problem, result.problem_column, result.result_message)),
            _safe_text("; ".join(f"{name}: {value}" for name, value in result.inputs)),
            *[_safe_text(outputs.get(name, "")) for name in output_names],
            _cell_text(result.request),
            _cell_text(result.payload),
        ])
    buffer = io.BytesIO()
    workbook.save(buffer)
    return buffer.getvalue()


def _output_names(results: Sequence[RowResult]) -> list[str]:
    names: list[str] = []
    for result in results:
        for name, _ in result.outputs:
            if name not in names:
                names.append(name)
    return names


def _joined_outputs(result: RowResult) -> dict[str, str]:
    """A name that appears more than once in one response (a repeated element) keeps every value, joined."""
    joined: dict[str, list[str]] = {}
    for name, value in result.outputs:
        joined.setdefault(name, []).append(value)
    return {name: " | ".join(values) for name, values in joined.items()}


def _success_label(result: RowResult) -> str:
    if not result.sent:
        return ""
    return "موفق" if result.success else "ناموفق"


def _safe_text(value: str) -> str:
    """A leading '=' would be written as a spreadsheet formula; a leading space defuses it."""
    return " " + value if value.startswith("=") else value


def _cell_text(value: str) -> str:
    text = _safe_text(value)
    if len(text) <= _MAX_CELL_CHARS:
        return text
    return text[: _MAX_CELL_CHARS - len(_CUT_MARK)] + _CUT_MARK
