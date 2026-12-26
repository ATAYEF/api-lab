import unittest

from backend import batch_service, draft_rules, excel_rules, wsdl_rules
from backend.models import BatchOptions, InputRow
from backend.profile_rules import bulk_profile, parse_profile, to_document
from backend.test_nested_inputs import ENDPOINT, WSDL


def operation():
    return wsdl_rules.parse_wsdl(WSDL).operations[0]


def saved_profile(constants):
    document = draft_rules.build_document(profile_id="p", service="S", endpoint=ENDPOINT, operation=operation(),
                                          title="Get", constants=constants)
    return parse_profile(document)


class BulkViewTests(unittest.TestCase):
    def test_a_fixed_value_is_still_a_column_of_the_excel_run_in_wsdl_order(self):
        profile = saved_profile({"request.ActivityType": "45"})
        names = [column.name for column in bulk_profile(profile).columns]
        self.assertIn("request.ActivityType", names)
        self.assertIn("request.StuffPayehID_List.arr", names)
        self.assertLess(names.index("request.ActivityType"), names.index("request.StuffPayehID_List.arr"))

    def test_the_manual_profile_keeps_the_fixed_value_and_no_column_for_it(self):
        profile = saved_profile({"request.ActivityType": "45"})
        self.assertNotIn("request.ActivityType", [column.name for column in profile.columns])
        self.assertTrue(any(item.source == "constant" and item.value == "45" for item in profile.body))

    def test_every_row_of_the_file_sends_its_own_value_for_a_fixed_parameter(self):
        profile = bulk_profile(saved_profile({"request.ActivityType": "45"}))
        rows = [InputRow(line=2, values={"request.ActivityType": "7", "request.StuffPayehID_List.arr": "1"}),
                InputRow(line=3, values={"request.ActivityType": "9", "request.StuffPayehID_List.arr": "2"})]
        options = BatchOptions(username="", password="")
        sent = [batch_service._body_values(profile, row, options) for row in rows]
        first = str(sent[0])
        second = str(sent[1])
        self.assertIn("'7'", first)
        self.assertIn("'9'", second)
        self.assertNotIn("'45'", first)

    def test_a_fixed_integer_keeps_its_type_in_the_excel_run(self):
        profile = bulk_profile(saved_profile({"request.ActivityType": "45"}))
        columns = {column.name: column for column in profile.columns}
        self.assertEqual(columns["request.ActivityType"].type, "positive_integer")
        header = [column.name for column in profile.columns]
        parsed = excel_rules.parse_rows(header, [(2, tuple("abc" if name == "request.ActivityType" else "1"
                                                             for name in header))], profile.columns)
        self.assertIsNotNone(parsed[0].problem)
        self.assertEqual(parsed[0].problem_column, "request.ActivityType")

    def test_profiles_saved_before_this_change_still_load_as_a_bulk_run(self):
        document = to_document(saved_profile({"request.ActivityType": "45"}))
        for item in document["body"]:
            for key in ("kind", "required", "unique", "multi"):
                item.pop(key, None)
        profile = parse_profile(document)
        self.assertIn("request.ActivityType", [column.name for column in bulk_profile(profile).columns])


class DuplicateRowTests(unittest.TestCase):
    COLUMNS = (
        excel_rules.Column(name="nationalCode", type="national_code", required=True, unique=True),
        excel_rules.Column(name="shippingRequest_Number", type="text", required=True, unique=False),
    )

    def _rows(self, values):
        return [excel_rules.InputRow(line=i + 2, values={"nationalCode": code, "shippingRequest_Number": number})
                for i, (code, number) in enumerate(values)]

    def test_the_same_national_code_with_other_values_is_not_an_error(self):
        rows = excel_rules.mark_duplicates(self._rows([("0078437849", "1000025"), ("0078437849", "100012")]),
                                           self.COLUMNS)
        self.assertEqual([row.problem for row in rows], [None, None])

    def test_an_exact_repeat_of_the_whole_row_is_blocked_on_every_copy(self):
        rows = excel_rules.mark_duplicates(self._rows([("0078437849", "1000025"), ("0078437849", "1000025"),
                                                       ("0078437849", "100012")]), self.COLUMNS)
        self.assertEqual([row.problem for row in rows], ["duplicate_row", "duplicate_row", None])


if __name__ == "__main__":
    unittest.main()
