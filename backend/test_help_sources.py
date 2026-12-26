import unittest

from backend import help_rules, wsdl_rules

WSDL = """<?xml version="1.0" encoding="utf-8"?>
<definitions xmlns="http://schemas.xmlsoap.org/wsdl/" xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/" xmlns:tns="http://tempuri.org/" xmlns:s="http://www.w3.org/2001/XMLSchema" targetNamespace="http://tempuri.org/">
  <types><s:schema elementFormDefault="qualified" targetNamespace="http://tempuri.org/">
    <s:element name="Op"><s:complexType><s:sequence>
      <s:element minOccurs="1" name="code" type="s:string" />
      <s:element minOccurs="0" name="count" type="s:int" />
    </s:sequence></s:complexType></s:element>
    <s:element name="OpResponse"><s:complexType><s:sequence><s:element minOccurs="0" name="OpResult" type="s:string" /></s:sequence></s:complexType></s:element>
  </s:schema></types>
  <message name="In"><part name="parameters" element="tns:Op" /></message>
  <message name="Out"><part name="parameters" element="tns:OpResponse" /></message>
  <portType name="P"><operation name="Op"><input message="tns:In" /><output message="tns:Out" /></operation></portType>
  <binding name="B" type="tns:P"><soap:binding transport="http://schemas.xmlsoap.org/soap/http" />
    <operation name="Op"><soap:operation soapAction="http://tempuri.org/Op" style="document" /></operation></binding>
  <service name="S"><port name="SP" binding="tns:B"><soap:address location="https://example.local/s.asmx" /></port></service>
</definitions>"""


class HelpSourceFieldTests(unittest.TestCase):
    def test_wsdl_fields_keep_type_and_required_flag(self):
        operation = wsdl_rules.parse_wsdl(WSDL).operations[0]
        fields = {field["name"]: field for field in help_rules.fields_from_wsdl(operation)}
        self.assertEqual(fields["code"]["type"], "رشته‌ای")
        self.assertTrue(fields["code"]["required"])
        self.assertEqual(fields["count"]["type"], "عددی")
        self.assertFalse(fields["count"]["required"])

    def test_names_only_source_is_plain_text_and_optional(self):
        fields = help_rules.fields_from_names(["username"])
        self.assertEqual(fields, [{"name": "username", "type": "رشته‌ای", "required": False, "label": ""}])

    def test_document_builds_from_plain_fields_without_a_profile(self):
        model = help_rules.build_document_from_fields(
            endpoint="https://example.local/s.asmx", operation="Op", title="سرویس",
            fields=help_rules.fields_from_names(["username"]),
            service={"title": "", "description": ""},
            method={"inputs": {"username": {"label": "نام کاربری", "description": ""}}, "outputs": {}, "codes": []},
            tree=None, default_code="",
        )
        self.assertEqual(model["heading"], "راهنمای سرویس سرویس")
        self.assertEqual(model["inputs"][0]["label"], "نام کاربری")
        self.assertEqual(model["codes"], [])


if __name__ == "__main__":
    unittest.main()
