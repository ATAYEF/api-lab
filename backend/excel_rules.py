"""Pure rules for input rows: column mapping, normalization by column type, validation, duplicates.

No file, network, or UI access happens here. The columns come from the selected service profile.
"""

from __future__ import annotations

import re
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import replace

from backend.models import InputRow
from backend.profile_rules import Column

ALLOWED_NATIONAL_CODE_LENGTHS = (10, 11)
_ASCII_DIGITS = re.compile(r"[0-9]+")
_DIGIT_MAP = str.maketrans("۰۱۲۳۴۵۶۷۸۹٠١٢٣٤٥٦٧٨٩", "0123456789" * 2)


class MissingColumnError(ValueError):
    def __init__(self, column: str) -> None:
        super().__init__(column)
        self.column = column


def normalize_digits(value: str) -> str:
    """Convert Persian and Arabic-Indic digits to ASCII and trim surrounding spaces."""
    return value.translate(_DIGIT_MAP).strip()


def map_columns(header: Sequence[object], columns: Sequence[Column]) -> dict[str, int]:
    found: dict[str, int] = {}
    for index, cell in enumerate(header):
        if cell is not None:
            found.setdefault(str(cell).strip().lower(), index)
    indexes: dict[str, int] = {}
    for column in columns:
        index = found.get(column.name.lower())
        if index is None:
            raise MissingColumnError(column.name)
        indexes[column.name] = index
    return indexes


def cell_text(value: object) -> str:
    if value is None:
        return ""
    if isinstance(value, float) and value.is_integer():
        value = int(value)  # Excel may store a number; never keep a trailing ".0"
    return str(value).strip()


def positive_integer(value: object) -> int | None:
    """Return a positive integer, or None when the value cannot be sent as one."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, float):
        if not value.is_integer():
            return None
        value = int(value)
    if isinstance(value, int):
        number = value
    else:
        text = normalize_digits(str(value)).replace(",", "")
        if not _ASCII_DIGITS.fullmatch(text):
            return None
        number = int(text)
    return number if number > 0 else None


def normalize_value(column: Column, raw: object, *, check_required: bool = False) -> tuple[object, str | None]:
    """Return (normalized value, problem code or None). A blank value is a problem only when required and checked."""
    if _is_blank(raw):
        empty: object = None if column.type == "positive_integer" else ""
        return empty, ("required_empty" if column.required and check_required else None)
    if column.type == "national_code":
        code = normalize_digits(cell_text(raw))
        if not _ASCII_DIGITS.fullmatch(code) or len(code) not in ALLOWED_NATIONAL_CODE_LENGTHS:
            # A code that lost its leading zero is rejected, never guessed.
            return code, "invalid_national_code"
        return code, None
    if column.type == "positive_integer":
        number = positive_integer(raw)
        return number, (None if number is not None else "invalid_positive_integer")
    return cell_text(raw), None


def parse_rows(
    header: Sequence[object],
    numbered_rows: Iterable[tuple[int, Sequence[object]]],
    columns: Sequence[Column],
) -> list[InputRow]:
    indexes = map_columns(header, columns)
    rows: list[InputRow] = []
    for line, cells in numbered_rows:
        raw = {column.name: _cell(cells, indexes[column.name]) for column in columns}
        if all(_is_blank(value) for value in raw.values()):
            continue
        # Excel uploads accept empty cells even in required columns; the service decides what an empty value means.
        rows.append(row_from_values(line, raw, columns, check_required=False))
    return mark_duplicates(rows, columns)


def row_from_values(
    line: int, raw_values: dict[str, object], columns: Sequence[Column], *, check_required: bool = False
) -> InputRow:
    """Normalize one row given as name -> raw value. Used for both Excel rows and manual entry."""
    values: dict[str, object] = {}
    problem: str | None = None
    problem_column: str | None = None
    for column in columns:
        value, code = normalize_value(column, raw_values.get(column.name), check_required=check_required)
        values[column.name] = value
        if code is not None and problem is None:
            problem, problem_column = code, column.name
    return InputRow(line=line, values=values, problem=problem, problem_column=problem_column)


def mark_duplicates(rows: list[InputRow], columns: Sequence[Column]) -> list[InputRow]:
    """Flag every valid row that is an exact repeat of another row: every column has the same value.

    A repeated value in one column alone is not a duplicate (the same national code may appear with other
    parameters). A repeated whole row would send the same request twice, so it is blocked until a person fixes the file.
    """
    names = [column.name for column in columns]

    def key(row: InputRow) -> tuple[str, ...]:
        return tuple("" if row.values.get(name) is None else str(row.values.get(name)) for name in names)

    counts = Counter(key(row) for row in rows if row.problem is None)
    marked = list(rows)
    for index, row in enumerate(marked):
        if row.problem is None and counts[key(row)] > 1:
            marked[index] = replace(row, problem="duplicate_row", problem_column=None)
    return marked


def _cell(cells: Sequence[object], index: int) -> object | None:
    return cells[index] if index < len(cells) else None


def _is_blank(value: object) -> bool:
    return value is None or (isinstance(value, str) and not value.strip())
