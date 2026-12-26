import re
import threading
import unittest

from backend import batch_service, excel_rules
from backend.models import BatchOptions
from backend.batch_service import run_batch
from backend.profile_rules import parse_profile

COLUMNS = [
    ("UserID", "text", True), ("Password", "text", True), ("NationalCode", "national_code", True),
    ("Year", "positive_integer", True), ("Type", "positive_integer", True), ("Quota", "positive_integer", True),
    ("CapacityIncreaseQuota", "positive_integer", False), ("QuotaDueToPartsAndTools", "positive_integer", False),
    ("IFIncreaseProductionQuota", "positive_integer", False),
]


def profile():
    return parse_profile({
        "id": "quota", "title": "WS9", "operation": "Update", "endpoint": "http://x.local/s", "service": "S",
        "soap_version": "1.1", "namespace": "http://tempuri.org/", "soap_action": "",
        "auth": {"type": "none"}, "credentials": {"username_label": "u", "password_label": "p"}, "run_settings": [],
        "columns": [{"name": n, "type": t, "required": r, "unique": False} for n, t, r in COLUMNS],
        "body": [{"element": n, "source": "column", "ref": n} for n, _, _ in COLUMNS]
                + [{"element": "CurrencyProductionList", "source": "empty", "ref": ""}],
        "result": {"code_element": "ErrorCode", "success_value": "0", "message_element": "ErrorDesc", "detail_element": ""},
    })


def profile_dict_with_group():
    """The same service, with a complex element Group whose only child is Item (an empty column)."""
    raw = {
        "id": "quota", "title": "WS9", "operation": "Update", "endpoint": "http://x.local/s", "service": "S",
        "soap_version": "1.1", "namespace": "http://tempuri.org/", "soap_action": "",
        "auth": {"type": "none"}, "credentials": {"username_label": "u", "password_label": "p"}, "run_settings": [],
        "columns": [{"name": "Quota", "type": "positive_integer", "required": True, "unique": False},
                    {"name": "Item", "type": "text", "required": False, "unique": False}],
        "body": [{"element": "Item", "path": "Group", "source": "column", "ref": "Item"}],
        "result": {"code_element": "ErrorCode", "success_value": "0", "message_element": "ErrorDesc",
                   "detail_element": ""},
    }
    return raw


def row_with(**overrides):
    values = {"UserID": "u", "Password": "p", "NationalCode": 14009729285, "Year": 1405, "Type": 1,
              "Quota": 72487039, "CapacityIncreaseQuota": None, "QuotaDueToPartsAndTools": None,
              "IFIncreaseProductionQuota": 1}
    values.update(overrides)
    columns = tuple(profile().columns) + (excel_rules.Column(name="Item", type="text", required=False, unique=False),)
    return excel_rules.row_from_values(1, values, columns)


def names(values):
    return [name for name, _ in values]


class EmptyOptionalElementTests(unittest.TestCase):
    options = BatchOptions(username="", password="", run_settings={}, extra_headers={})

    def test_empty_optional_elements_are_not_sent(self):
        sent = names(batch_service._body_values(profile(), row_with(), self.options))
        self.assertNotIn("CapacityIncreaseQuota", sent)
        self.assertNotIn("QuotaDueToPartsAndTools", sent)
        self.assertIn("Quota", sent)
        self.assertIn("IFIncreaseProductionQuota", sent)

    def test_empty_required_field_is_not_sent_either(self):
        sent = names(batch_service._body_values(profile(), row_with(Quota=None), self.options))
        self.assertNotIn("Quota", sent)

    def test_unfilled_fields_are_absent_from_the_envelope(self):
        from backend import soap_rules
        values = batch_service._body_values(profile(), row_with(Quota=None), self.options)
        envelope = soap_rules.build_envelope(profile(), values, "", "")
        self.assertNotIn("<tns:Quota", envelope)
        self.assertNotIn("CapacityIncreaseQuota", envelope)
        self.assertNotIn("xsi:nil", envelope)

    def test_empty_list_element_is_kept(self):
        sent = dict(batch_service._body_values(profile(), row_with(), self.options))
        self.assertEqual(sent["CurrencyProductionList"], "")  # 'empty' source: rendered as <tns:X/>

    def test_complex_parent_is_not_sent_when_none_of_its_children_is_filled(self):
        from backend import soap_rules
        group_profile = parse_profile(profile_dict_with_group())
        values = batch_service._body_values(group_profile, row_with(), self.options)
        envelope = soap_rules.build_envelope(group_profile, values, "", "")
        self.assertNotIn("<tns:Group", envelope)

    def test_complex_parent_is_sent_with_its_filled_child(self):
        from backend import soap_rules
        group_profile = parse_profile(profile_dict_with_group())
        values = batch_service._body_values(group_profile, row_with(Item="x"), self.options)
        envelope = soap_rules.build_envelope(group_profile, values, "", "")
        self.assertIn("<tns:Group><tns:Item>x</tns:Item></tns:Group>", envelope)

class StrictNumberServiceTests(unittest.TestCase):
    """A service that refuses an empty number, as the real one did: the row must now succeed."""

    class Strict:
        seen = []

        def __init__(self, url, timeout):
            pass

        def post(self, envelope, headers):
            StrictNumberServiceTests.Strict.seen.append(envelope)
            if re.search(r"<tns:\w+></tns:\w+>", envelope) and re.search(r"<tns:(CapacityIncreaseQuota|QuotaDueToPartsAndTools)></", envelope):
                return 500, ("<s:Envelope xmlns:s='http://schemas.xmlsoap.org/soap/envelope/'><s:Body><s:Fault>"
                             "<faultstring>Input string was not in a correct format.</faultstring></s:Fault></s:Body></s:Envelope>")
            return 200, "<E><B><R><ErrorCode>0</ErrorCode><ErrorDesc>ok</ErrorDesc></R></B></E>"

    def test_row_five_style_input_succeeds(self):
        results = []
        run_batch([row_with()], profile(), EmptyOptionalElementTests.options, self.Strict("u", 5),
                  cancel_event=threading.Event(), on_result=results.append, delay_seconds=0)
        self.assertTrue(results[0].success, results[0].result_message)


if __name__ == "__main__":
    unittest.main()
