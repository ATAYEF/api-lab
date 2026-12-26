import io
import unittest

from openpyxl import load_workbook

from backend import excel_io, messages
from backend.models import RowResult


def result(success=True, sent=True, problem=None):
    return RowResult(
        line=2, values={"A": "1"}, sent=sent, success=success, http_status=200, result_code="0",
        result_message="ok", result_detail="", problem=problem, problem_column="A" if problem else None,
    )


class MessageTests(unittest.TestCase):
    """The program is Persian-only: every code renders Persian text and unknown codes stay visible."""

    def test_known_code_renders_persian(self):
        self.assertEqual(messages.text("busy"), "یک ارسال در حال انجام است")

    def test_parameters_are_filled(self):
        self.assertIn("«Quota»", messages.text("required_empty", column="Quota"))

    def test_missing_parameter_keeps_a_placeholder(self):
        self.assertIn("{column}", messages.text("required_empty"))

    def test_unknown_code_is_returned_as_is(self):
        self.assertEqual(messages.text("no_such_code"), "no_such_code")

    def test_row_notes_follow_the_problem(self):
        self.assertIn("«Code»", messages.result_note("required_empty", "Code", ""))
        self.assertEqual(messages.result_note(None, None, "from service"), "from service")


class ResultFileTests(unittest.TestCase):
    def rows(self):
        data = excel_io.write_results(
            [result(), result(success=False), result(sent=False, success=False, problem="required_empty")], ["A"]
        )
        sheet = load_workbook(io.BytesIO(data)).active
        return sheet, list(sheet.iter_rows(min_row=2, values_only=True))

    def test_persian_result_file_labels(self):
        sheet, rows = self.rows()
        self.assertTrue(sheet.sheet_view.rightToLeft)
        self.assertEqual([row[2] for row in rows], ["بله", "بله", "خیر"])
        # columns: Line, A, Sent, SentAt, MethodName, Success, ...
        self.assertEqual([row[5] for row in rows], ["موفق", "ناموفق", None])  # an empty cell reads back as None
        self.assertIn("«A»", rows[2][-4])  # the note column, before the input, request and response columns

    def test_template_is_rtl(self):
        sheet = load_workbook(io.BytesIO(excel_io.write_template(["A", "B"]))).active
        self.assertTrue(sheet.sheet_view.rightToLeft)


if __name__ == "__main__":
    unittest.main()
