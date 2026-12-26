import unittest

from backend import wsdl_rules

XSD_NS = "http://www.w3.org/2001/XMLSchema"
BASE = "https://svc.local/s.asmx?wsdl"
XSD = """<?xml version="1.0"?><s:schema xmlns:s="http://www.w3.org/2001/XMLSchema" xmlns:tns="http://tempuri.org/"
 targetNamespace="http://tempuri.org/" elementFormDefault="qualified">
<s:complexType name="Info"><s:sequence>
  <s:element minOccurs="0" name="Name" type="s:string"/>
  <s:element minOccurs="0" maxOccurs="unbounded" name="Items" type="tns:Item"/>
</s:sequence></s:complexType>
<s:complexType name="Item"><s:sequence><s:element minOccurs="0" name="Code" type="s:string"/></s:sequence></s:complexType>
</s:schema>"""


def wsdl(import_location="types.xsd", result_type="tns:Info", extra_types=""):
    imports = f'<s:import namespace="http://tempuri.org/" schemaLocation="{import_location}"/>' if import_location else ""
    return f"""<?xml version="1.0"?><definitions xmlns="http://schemas.xmlsoap.org/wsdl/" xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/"
 xmlns:tns="http://tempuri.org/" xmlns:s="http://www.w3.org/2001/XMLSchema" targetNamespace="http://tempuri.org/">
<types><s:schema elementFormDefault="qualified" targetNamespace="http://tempuri.org/">{imports}
<s:element name="Get"><s:complexType><s:sequence><s:element minOccurs="0" name="username" type="s:string"/></s:sequence></s:complexType></s:element>
<s:element name="GetResponse"><s:complexType><s:sequence><s:element minOccurs="0" name="GetResult" type="{result_type}"/></s:sequence></s:complexType></s:element>
{extra_types}
</s:schema></types>
<message name="In"><part name="parameters" element="tns:Get"/></message>
<message name="Out"><part name="parameters" element="tns:GetResponse"/></message>
<portType name="Svc"><operation name="Get"><input message="tns:In"/><output message="tns:Out"/></operation></portType>
<binding name="SvcSoap" type="tns:Svc"><soap:binding transport="http://schemas.xmlsoap.org/soap/http"/>
<operation name="Get"><soap:operation soapAction="http://tempuri.org/Get"/></operation></binding>
<service name="Svc"><port name="P" binding="tns:SvcSoap"><soap:address location="https://svc.local/s"/></port></service>
</definitions>"""


def child_names(nodes):
    return {node.name: child_names(node.children) for node in nodes}


class ExternalSchemaTests(unittest.TestCase):
    def test_the_imported_file_gives_the_types_of_the_output(self):
        requested = []

        def fetch(url):
            requested.append(url)
            return XSD

        service = wsdl_rules.parse_wsdl(wsdl(), base_url=BASE, fetch_schema=fetch)
        self.assertEqual(requested, ["https://svc.local/types.xsd"])
        self.assertEqual(child_names(service.operations[0].output_tree[0].children),
                         {"GetResult": {"Name": {}, "Items": {"Code": {}}}})

    def test_without_a_reader_the_file_is_not_followed(self):
        service = wsdl_rules.parse_wsdl(wsdl(), base_url=BASE)
        self.assertEqual(child_names(service.operations[0].output_tree[0].children), {"GetResult": {}})

    def test_a_file_on_another_host_is_not_read(self):
        requested = []
        wsdl_rules.parse_wsdl(wsdl(import_location="https://other.example/types.xsd"), base_url=BASE,
                              fetch_schema=lambda url: requested.append(url) or XSD)
        self.assertEqual(requested, [])

    def test_a_file_that_cannot_be_read_is_skipped(self):
        def fetch(url):
            raise OSError("unreachable")
        service = wsdl_rules.parse_wsdl(wsdl(), base_url=BASE, fetch_schema=fetch)
        self.assertEqual(child_names(service.operations[0].output_tree[0].children), {"GetResult": {}})

    def test_a_declaration_in_the_wsdl_is_kept_over_the_file(self):
        inline = ('<s:complexType name="Info"><s:sequence><s:element minOccurs="0" name="Own" type="s:string"/>'
                  '</s:sequence></s:complexType>')
        service = wsdl_rules.parse_wsdl(wsdl(extra_types=inline), base_url=BASE, fetch_schema=lambda url: XSD)
        self.assertEqual(child_names(service.operations[0].output_tree[0].children), {"GetResult": {"Own": {}}})


if __name__ == "__main__":
    unittest.main()


class SchemaNoteTests(unittest.TestCase):
    def test_a_file_on_another_host_is_reported_with_its_location(self):
        service = wsdl_rules.parse_wsdl(wsdl(import_location="https://other.example/types.xsd"), base_url=BASE,
                                        fetch_schema=lambda url: XSD)
        self.assertEqual(len(service.schema_notes), 1)
        self.assertIn("https://other.example/types.xsd", service.schema_notes[0])

    def test_a_file_that_cannot_be_read_is_reported_with_the_reason(self):
        def fetch(url):
            raise OSError("401 Unauthorized")
        service = wsdl_rules.parse_wsdl(wsdl(), base_url=BASE, fetch_schema=fetch)
        self.assertEqual(len(service.schema_notes), 1)
        self.assertIn("401 Unauthorized", service.schema_notes[0])

    def test_nothing_is_reported_when_every_file_is_read(self):
        service = wsdl_rules.parse_wsdl(wsdl(), base_url=BASE, fetch_schema=lambda url: XSD)
        self.assertEqual(service.schema_notes, ())
