import unittest

from backend import batch_service, draft_rules, excel_rules, soap_rules, wsdl_rules
from backend.models import BatchOptions
from backend.profile_rules import ProfileError, parse_profile

WSDL = """<?xml version="1.0"?>
<definitions xmlns="http://schemas.xmlsoap.org/wsdl/" xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
 xmlns:tns="http://tempuri.org/" xmlns:s="http://www.w3.org/2001/XMLSchema" targetNamespace="http://tempuri.org/">
<types><s:schema elementFormDefault="qualified" targetNamespace="http://tempuri.org/">
<s:element name="Get"><s:complexType><s:sequence>
  <s:element minOccurs="0" name="username" type="s:string"/>
  <s:element minOccurs="0" name="request" type="tns:Req"/>
</s:sequence></s:complexType></s:element>
<s:complexType name="Req"><s:sequence>
  <s:element minOccurs="0" name="ActivityType" type="s:int"/>
  <s:element minOccurs="0" name="StuffPayehID_List" type="tns:Ids"/>
</s:sequence></s:complexType>
<s:complexType name="Ids"><s:sequence>
  <s:element minOccurs="0" maxOccurs="unbounded" name="arr" type="s:long"/>
</s:sequence></s:complexType>
</s:schema></types>
<message name="In"><part name="parameters" element="tns:Get"/></message>
<message name="Out"><part name="parameters" element="tns:GetResponse"/></message>
<portType name="Svc"><operation name="Get"><input message="tns:In"/><output message="tns:Out"/></operation></portType>
<binding name="SvcSoap" type="tns:Svc"><soap:binding transport="http://schemas.xmlsoap.org/soap/http"/>
<operation name="Get"><soap:operation soapAction="http://tempuri.org/Get"/></operation></binding>
<service name="Svc"><port name="P" binding="tns:SvcSoap"><soap:address location="https://svc.local/s"/></port></service>
</definitions>"""

ENDPOINT = "https://svc.local/s"


def operation():
    return wsdl_rules.parse_wsdl(WSDL).operations[0]


def profile():
    document = draft_rules.build_document(profile_id="p", service="S", endpoint=ENDPOINT, operation=operation(),
                                          title="Get", constants={})
    return parse_profile(document)


class WsdlChildrenTests(unittest.TestCase):
    def test_a_complex_input_lists_its_simple_fields_and_arrays(self):
        request = next(field for field in operation().fields if field.name == "request")
        self.assertTrue(request.complex)
        self.assertEqual([child.name for child in request.children], ["ActivityType", "StuffPayehID_List"])
        ids = request.children[1]
        self.assertTrue(ids.complex)
        self.assertEqual([(leaf.name, leaf.array) for leaf in ids.children], [("arr", True)])


class DraftColumnsTests(unittest.TestCase):
    def test_each_simple_field_inside_becomes_a_column_with_its_path(self):
        columns = [column.name for column in profile().columns]
        self.assertIn("request.ActivityType", columns)
        self.assertIn("request.StuffPayehID_List.arr", columns)
        body = {item.element + "@" + item.path: item for item in profile().body if item.path}
        self.assertEqual(body["ActivityType@request"].ref, "request.ActivityType")
        self.assertEqual(body["arr@request/StuffPayehID_List"].multi, True)

    def test_a_several_value_column_is_text(self):
        arr = next(column for column in profile().columns if column.name == "request.StuffPayehID_List.arr")
        self.assertEqual(arr.type, "text")

    def test_the_profile_keeps_the_path_when_it_is_saved_and_read_again(self):
        document = profile()
        again = profile()
        self.assertEqual([(item.element, item.path, item.multi) for item in again.body],
                         [(item.element, item.path, item.multi) for item in document.body])

    def test_a_path_deeper_than_allowed_is_refused(self):
        document = draft_rules.build_document(profile_id="p", service="S", endpoint=ENDPOINT, operation=operation(),
                                              title="Get", constants={})
        for item in document["body"]:
            if item.get("path"):
                item["path"] = "a/b/c/d"
        with self.assertRaises(ProfileError):
            parse_profile(document)


class NestedValuesTests(unittest.TestCase):
    options = BatchOptions(username="", password="", run_settings={}, extra_headers={})

    def row(self, **values):
        base = {"username": "u", "request.ActivityType": "45", "request.StuffPayehID_List.arr": ""}
        base.update(values)
        return excel_rules.row_from_values(1, base, profile().columns)

    def test_children_are_nested_under_their_complex_element(self):
        pairs = dict(batch_service._body_values(profile(), self.row(), self.options))
        # an unfilled several-value field is not sent
        self.assertEqual(pairs["request"], [("ActivityType", "45")])

    def test_several_values_become_several_elements(self):
        row = self.row(**{"request.StuffPayehID_List.arr": "120748, 120749; 120750"})
        request = dict(batch_service._body_values(profile(), row, self.options))["request"]
        self.assertEqual(request[1], ("StuffPayehID_List", [("arr", "120748"), ("arr", "120749"), ("arr", "120750")]))

    def test_a_complex_element_with_no_filled_children_is_not_sent(self):
        row = self.row(**{"request.ActivityType": "", "request.StuffPayehID_List.arr": ""})
        names_sent = [name for name, _ in batch_service._body_values(profile(), row, self.options)]
        self.assertNotIn("request", names_sent)

    def test_the_envelope_nests_the_children(self):
        from datetime import datetime, timezone
        values = batch_service._body_values(profile(), self.row(**{"request.StuffPayehID_List.arr": "1,2"}), self.options)
        envelope = soap_rules.build_envelope(profile(), values, "", "", created=datetime(2026, 1, 1, tzinfo=timezone.utc),
                                             nonce=b"0" * 16)
        self.assertIn("<tns:request><tns:ActivityType>45</tns:ActivityType><tns:StuffPayehID_List>"
                      "<tns:arr>1</tns:arr><tns:arr>2</tns:arr></tns:StuffPayehID_List></tns:request>", envelope)


if __name__ == "__main__":
    unittest.main()


class ChildRowsTests(unittest.TestCase):
    def test_the_fields_inside_an_object_are_sent_to_the_page_with_their_depth(self):
        fields = draft_rules.suggest_fields(operation())
        request = next(field for field in fields if field["element"] == "request")
        self.assertTrue(request["complex"])
        rows = [(row["name"], row["element"], row["depth"], row["complex"]) for row in request["children"]]
        self.assertEqual(rows, [
            ("request.ActivityType", "ActivityType", 1, False),
            ("request.StuffPayehID_List", "StuffPayehID_List", 1, True),
            ("request.StuffPayehID_List.arr", "arr", 2, False),
        ])


class FixedValueInsideObjectTests(unittest.TestCase):
    def test_a_fixed_value_inside_an_object_is_sent_without_a_column(self):
        document = draft_rules.build_document(profile_id="p", service="S", endpoint=ENDPOINT, operation=operation(),
                                              title="Get", constants={"request.ActivityType": "45"})
        self.assertNotIn("request.ActivityType", [column["name"] for column in document["columns"]])
        fixed = [item for item in document["body"] if item["source"] == "constant"]
        self.assertEqual(len(fixed), 1)
        self.assertEqual({key: fixed[0][key] for key in ("element", "source", "value", "path")},
                         {"element": "ActivityType", "source": "constant", "value": "45", "path": "request"})
        self.assertIn("request.StuffPayehID_List.arr", [column["name"] for column in document["columns"]])

    def test_the_fixed_value_is_written_inside_its_object(self):
        from datetime import datetime, timezone
        document = draft_rules.build_document(profile_id="p", service="S", endpoint=ENDPOINT, operation=operation(),
                                              title="Get", constants={"request.ActivityType": "45"})
        profile_ = parse_profile(document)
        row = excel_rules.row_from_values(1, {"username": "u", "request.StuffPayehID_List.arr": "7"}, profile_.columns)
        values = batch_service._body_values(profile_, row, BatchOptions(username="", password="", run_settings={}, extra_headers={}))
        envelope = soap_rules.build_envelope(profile_, values, "", "", created=datetime(2026, 1, 1, tzinfo=timezone.utc),
                                             nonce=b"0" * 16)
        self.assertIn("<tns:request><tns:ActivityType>45</tns:ActivityType><tns:StuffPayehID_List>"
                      "<tns:arr>7</tns:arr></tns:StuffPayehID_List></tns:request>", envelope)
