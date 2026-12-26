"""A list or an object whose type lives in another namespace (WCF data contracts): its elements are written in that
namespace, so the server reads the values instead of an empty list."""

import unittest
from datetime import datetime, timezone

from backend import batch_service, draft_rules, excel_rules, soap_rules, wsdl_rules
from backend.models import BatchOptions
from backend.profile_rules import ProfileError, parse_profile

ARRAYS = "http://schemas.microsoft.com/2003/10/Serialization/Arrays"
WSDL = """<?xml version="1.0"?>
<wsdl:definitions xmlns:wsdl="http://schemas.xmlsoap.org/wsdl/" xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
 xmlns:tns="http://tempuri.org/" xmlns:xs="http://www.w3.org/2001/XMLSchema" targetNamespace="http://tempuri.org/">
<wsdl:types><xs:schema elementFormDefault="qualified" targetNamespace="http://tempuri.org/"
 xmlns:q="http://schemas.microsoft.com/2003/10/Serialization/Arrays">
<xs:import namespace="http://schemas.microsoft.com/2003/10/Serialization/Arrays" schemaLocation="https://svc.local/s?xsd=xsd3"/>
<xs:element name="GetStuffs"><xs:complexType><xs:sequence>
  <xs:element minOccurs="0" name="username" nillable="true" type="xs:string"/>
  <xs:element minOccurs="0" name="StuffCodeList" nillable="true" type="q:ArrayOfstring"/>
</xs:sequence></xs:complexType></xs:element>
</xs:schema></wsdl:types>
<wsdl:message name="In"><wsdl:part name="parameters" element="tns:GetStuffs"/></wsdl:message>
<wsdl:message name="Out"><wsdl:part name="parameters" element="tns:GetStuffsResponse"/></wsdl:message>
<wsdl:portType name="Svc"><wsdl:operation name="GetStuffs"><wsdl:input message="tns:In"/><wsdl:output message="tns:Out"/></wsdl:operation></wsdl:portType>
<wsdl:binding name="B" type="tns:Svc"><soap:binding transport="http://schemas.xmlsoap.org/soap/http"/>
<wsdl:operation name="GetStuffs"><soap:operation soapAction="http://tempuri.org/GetStuffs"/></wsdl:operation></wsdl:binding>
<wsdl:service name="Svc"><wsdl:port name="P" binding="tns:B"><soap:address location="https://svc.local/s"/></wsdl:port></wsdl:service>
</wsdl:definitions>"""
ARRAY_SCHEMA = """<?xml version="1.0"?>
<xs:schema elementFormDefault="qualified" targetNamespace="http://schemas.microsoft.com/2003/10/Serialization/Arrays"
 xmlns:xs="http://www.w3.org/2001/XMLSchema">
<xs:complexType name="ArrayOfstring"><xs:sequence>
  <xs:element minOccurs="0" maxOccurs="unbounded" name="string" nillable="true" type="xs:string"/>
</xs:sequence></xs:complexType></xs:schema>"""
OPTIONS = BatchOptions(username="", password="", run_settings={}, extra_headers={})


def operation():
    return wsdl_rules.parse_wsdl(WSDL, base_url="https://svc.local/s?wsdl", fetch_schema=lambda url: ARRAY_SCHEMA).operations[0]


def profile(constants=None):
    document = draft_rules.build_document(profile_id="p", service="S", endpoint="https://svc.local/s", operation=operation(),
                                          title="GetStuffs", constants=constants or {})
    return parse_profile(document)


def envelope(profile_, values):
    return soap_rules.build_envelope(profile_, values, "", "", created=datetime(2026, 1, 1, tzinfo=timezone.utc), nonce=b"0" * 16)


class NamespaceDiscoveryTests(unittest.TestCase):
    def test_the_list_item_is_in_the_namespace_of_its_own_schema(self):
        stuffs = next(field for field in operation().fields if field.name == "StuffCodeList")
        self.assertEqual(stuffs.namespace, "http://tempuri.org/")
        self.assertTrue(stuffs.complex)
        item = stuffs.children[0]
        self.assertEqual((item.name, item.array, item.namespace), ("string", True, ARRAYS))

    def test_only_a_namespace_that_differs_from_the_service_is_marked(self):
        body = {item.element: item for item in profile().body}
        self.assertIsNone(body["username"].ns)
        self.assertEqual(body["string"].ns, ARRAYS)
        self.assertEqual(body["string"].path, "StuffCodeList")
        self.assertEqual(body["string"].path_ns, ())  # StuffCodeList itself is in the service namespace


class NamespacedRequestTests(unittest.TestCase):
    def values(self, text, **more):
        row = excel_rules.row_from_values(1, {"username": "AMN", "StuffCodeList.string": text, **more}, profile().columns)
        return batch_service._body_values(profile(), row, OPTIONS)

    def test_the_item_is_written_in_the_namespace_of_the_list_type(self):
        xml = envelope(profile(), self.values("2800019447586"))
        self.assertIn(f'<tns:StuffCodeList><ns1:string xmlns:ns1="{ARRAYS}">2800019447586</ns1:string></tns:StuffCodeList>', xml)
        self.assertNotIn("<tns:string>", xml)

    def test_several_values_become_several_items(self):
        xml = envelope(profile(), self.values("111, 222\n333"))
        self.assertEqual(xml.count("</ns1:string>") + xml.count("</ns2:string>") + xml.count("</ns3:string>"), 3)
        for value in ("111", "222", "333"):
            self.assertIn(f">{value}</ns", xml)

    def test_the_shown_input_path_has_no_namespace_mark(self):
        pairs = batch_service.flatten_inputs(self.values("1"))
        self.assertIn(("StuffCodeList/string", "1"), pairs)

    def test_a_fixed_value_with_several_items_is_split_too(self):
        fixed = profile({"StuffCodeList.string": "10, 20"})
        values = batch_service._body_values(fixed, excel_rules.row_from_values(1, {"username": "AMN"}, fixed.columns), OPTIONS)
        items = dict(values)["StuffCodeList"]
        self.assertEqual([value for _, value in items], ["10", "20"])

    def test_a_profile_saved_before_namespaces_is_still_read_and_sent_as_before(self):
        document = draft_rules.build_document(profile_id="p", service="S", endpoint="https://svc.local/s", operation=operation(),
                                              title="GetStuffs", constants={})
        for item in document["body"]:
            item.pop("ns", None)
            item.pop("path_ns", None)
        old = parse_profile(document)
        row = excel_rules.row_from_values(1, {"username": "u", "StuffCodeList.string": "7"}, old.columns)
        self.assertIn("<tns:string>7</tns:string>", envelope(old, batch_service._body_values(old, row, OPTIONS)))

    def test_a_namespace_with_spaces_is_refused(self):
        document = draft_rules.build_document(profile_id="p", service="S", endpoint="https://svc.local/s", operation=operation(),
                                              title="GetStuffs", constants={})
        document["body"][1]["ns"] = "bad namespace"
        with self.assertRaises(ProfileError):
            parse_profile(document)


class SendEmptyTests(unittest.TestCase):
    """A service may answer nothing when an element is missing but work when it is there and empty (as SoapUI sends it)."""

    def test_a_field_marked_empty_is_sent_as_an_empty_element_not_left_out(self):
        mark = draft_rules.EMPTY_MARK
        marked = profile({"username": mark, "StuffCodeList.string": mark})
        row = excel_rules.row_from_values(1, {}, marked.columns)
        xml = envelope(marked, batch_service._body_values(marked, row, OPTIONS))
        self.assertIn("<tns:username/>", xml)
        self.assertRegex(xml, r'<tns:StuffCodeList><ns\d:string xmlns:ns\d="[^"]+"/></tns:StuffCodeList>')
        self.assertEqual(marked.columns, ())

    def test_a_field_marked_null_is_sent_as_a_nil_element(self):
        marked = profile({"username": draft_rules.NULL_MARK})
        row = excel_rules.row_from_values(1, {}, marked.columns)
        values = batch_service._body_values(marked, row, OPTIONS)
        self.assertIn('<tns:username xsi:nil="true"/>', envelope(marked, values))
        self.assertIn(("username", "null"), batch_service.flatten_inputs(values))

    def test_without_the_mark_an_unfilled_field_is_still_not_sent(self):
        plain = profile()
        row = excel_rules.row_from_values(1, {"username": ""}, plain.columns)
        xml = envelope(plain, batch_service._body_values(plain, row, OPTIONS))
        self.assertNotIn("username", xml)


class UnqualifiedElementsTests(unittest.TestCase):
    def test_elements_of_an_unqualified_schema_are_written_without_a_namespace(self):
        wsdl = WSDL.replace('elementFormDefault="qualified" targetNamespace="http://tempuri.org/"',
                            'targetNamespace="http://tempuri.org/"', 1)
        found = wsdl_rules.parse_wsdl(wsdl, base_url="https://svc.local/s?wsdl", fetch_schema=lambda url: ARRAY_SCHEMA).operations[0]
        self.assertEqual(next(field for field in found.fields if field.name == "username").namespace, "")
        self.assertEqual(soap_rules._render_body([(soap_rules.qualified("username", ""), "x")]), '<username xmlns="">x</username>')


if __name__ == "__main__":
    unittest.main()
