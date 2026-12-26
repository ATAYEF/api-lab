import io
import json
import unittest

from openpyxl import load_workbook

from backend import response_xlsx


def _rows(data):
    sheet = load_workbook(io.BytesIO(data)).active
    return [[cell.value for cell in row] for row in sheet.iter_rows()]


class ResponseXlsxTests(unittest.TestCase):
    def test_list_inside_an_object_becomes_one_row_per_record(self):
        body = json.dumps({"Status": 1, "Data": [{"Id": "1", "Title": "الف", "Ids": ["x", "y"]}, {"Id": "2", "Title": "ب"}]})
        rows = _rows(response_xlsx.build(body))
        self.assertEqual(rows[0], ["Id", "Title", "Ids[0]", "Ids[1]"])
        self.assertEqual(rows[1][:2], ["1", "الف"])
        self.assertEqual(len(rows), 3)

    def test_single_object_is_one_row_and_text_is_one_cell(self):
        self.assertEqual(_rows(response_xlsx.build('{"a": {"b": 1}}')), [["a.b"], ["1"]])
        self.assertEqual(_rows(response_xlsx.build("plain")), [["response"], ["plain"]])

    def test_formula_text_is_defused(self):
        self.assertEqual(_rows(response_xlsx.build('[{"a": "=1+1"}]'))[1], [" =1+1"])


if __name__ == "__main__":
    unittest.main()
