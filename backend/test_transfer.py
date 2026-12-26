import unittest

from backend import transfer_rules as t

SOAPUI = """<?xml version="1.0"?>
<con:soapui-project name="Demo" xmlns:con="http://eviware.com/soapui/config">
 <con:interface name="Svc" definition="http://svc.local/s.asmx?wsdl">
  <con:operation name="GetA"><con:call name="Request 1">
    <con:endpoint>http://svc.local/s.asmx</con:endpoint>
    <con:request><![CDATA[<soapenv:Envelope xmlns:soapenv="http://schemas.xmlsoap.org/soap/envelope/" xmlns:tns="http://tempuri.org/"><soapenv:Body><tns:GetA><tns:x>1</tns:x><tns:y>?</tns:y></tns:GetA></soapenv:Body></soapenv:Envelope>]]></con:request>
  </con:call></con:operation>
  <con:operation name="NoSample"><con:call><con:endpoint>http://svc.local/s.asmx</con:endpoint></con:call></con:operation>
 </con:interface>
</con:soapui-project>"""


class SoapUiTests(unittest.TestCase):
    def test_operations_endpoint_and_sample_values(self):
        project = t.parse_soapui_project(SOAPUI)
        self.assertEqual(project.name, "Demo")
        first = project.operations[0]
        self.assertEqual((first.operation, first.endpoint), ("GetA", "http://svc.local/s.asmx"))
        self.assertEqual(first.sample, {"x": "1", "y": ""})  # '?' is an empty value

    def test_operation_without_request_is_kept_with_a_warning(self):
        project = t.parse_soapui_project(SOAPUI)
        self.assertEqual(project.operations[1].sample, {})
        self.assertTrue(any("NoSample" in warning for warning in project.warnings))

    def test_refuses_other_files_and_entities(self):
        with self.assertRaises(t.TransferError) as raised:
            t.parse_soapui_project("<root/>")
        self.assertEqual(raised.exception.code, "import_not_soapui")
        with self.assertRaises(t.TransferError):
            t.parse_soapui_project("<!DOCTYPE x [<!ENTITY a 'b'>]><x/>")
        with self.assertRaises(t.TransferError):
            t.parse_soapui_project("<<broken")

    def test_envelope_takes_first_occurrence_of_each_leaf(self):
        values = t.envelope_values("<e:Envelope xmlns:e='urn:x'><e:Body><W><a>1</a><b><a>2</a></b></W></e:Body></e:Envelope>")
        self.assertEqual(values, {"a": "1"})


REST_PROJECT = """<?xml version="1.0"?>
<con:soapui-project name="REST demo" xmlns:con="http://eviware.com/soapui/config" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <con:interface xsi:type="con:RestService" name="https://rest.local" type="rest">
  <con:endpoints><con:endpoint>https://rest.local</con:endpoint></con:endpoints>
  <con:resource name="r" path="/items">
   <con:method name="r 1" method="POST">
    <con:request name="Request 1"><con:endpoint>https://rest.local</con:endpoint></con:request>
   </con:method>
  </con:resource>
 </con:interface>
</con:soapui-project>"""


REST_PROJECT_WITH_AUTH = """<?xml version="1.0"?>
<con:soapui-project name="REST demo" xmlns:con="http://eviware.com/soapui/config" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <con:interface xsi:type="con:RestService" name="https://rest.local" type="rest">
  <con:endpoints><con:endpoint>https://rest.local</con:endpoint></con:endpoints>
  <con:resource name="items" path="/items/1">
   <con:method name="items 1" method="POST">
    <con:request name="Request 1" mediaType="application/json">
     <con:endpoint>https://rest.local</con:endpoint>
     <con:request>{"code": "1"}</con:request>
     <con:credentials><con:username>user1</con:username><con:password> p w </con:password><con:authType>Global HTTP Settings</con:authType></con:credentials>
    </con:request>
   </con:method>
  </con:resource>
 </con:interface>
</con:soapui-project>"""


SOAP12_PROJECT = """<?xml version="1.0"?>
<con:soapui-project name="Two bindings" xmlns:con="http://eviware.com/soapui/config" xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">
 <con:interface xsi:type="con:WsdlInterface" name="Svc12" type="wsdl" soapVersion="1_2" definition="http://svc.local/s.asmx?wsdl">
  <con:operation name="GetA"><con:call><con:endpoint>http://svc.local/soap12</con:endpoint>
   <con:request><![CDATA[<s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope"><s:Body><GetA xmlns="http://tempuri.org/"><x>5</x></GetA></s:Body></s:Envelope>]]></con:request>
  </con:call></con:operation>
 </con:interface>
</con:soapui-project>"""


class SoapVersionTests(unittest.TestCase):
    def test_interface_version_is_read_for_each_operation(self):
        project = t.parse_soapui_project(SOAP12_PROJECT)
        self.assertEqual(project.operations[0].soap_version, "1.2")
        self.assertEqual(project.operations[0].sample, {"x": "5"})

    def test_interface_without_version_leaves_it_empty(self):
        project = t.parse_soapui_project(SOAPUI)
        self.assertEqual(project.operations[0].soap_version, "")


class ImportedEndpointTests(unittest.TestCase):
    def test_only_https_soap11_endpoints_are_imported(self):
        self.assertTrue(t.is_imported_endpoint("https://sr.local/services/Svc.HttpsSoap11Endpoint"))
        self.assertFalse(t.is_imported_endpoint("http://sr.local/services/Svc.HttpSoap11Endpoint"))
        self.assertFalse(t.is_imported_endpoint("https://sr.local/services/Svc.HttpsSoap12Endpoint"))
        self.assertFalse(t.is_imported_endpoint("http://sr.local/services/Svc.HttpSoap12Endpoint"))

    def test_selection_reports_how_many_were_left_out(self):
        ops = (
            t.SoapUiOperation(endpoint="https://a.local/Svc.HttpsSoap11Endpoint", definition="d", operation="A"),
            t.SoapUiOperation(endpoint="http://a.local/Svc.HttpSoap11Endpoint", definition="d", operation="B"),
            t.SoapUiOperation(endpoint="https://a.local/Svc.HttpsSoap12Endpoint", definition="d", operation="C"),
        )
        kept, left_out = t.select_soap_operations(ops)
        self.assertEqual([item.operation for item in kept], ["A"])
        self.assertEqual(left_out, 2)


class BasicCredentialTests(unittest.TestCase):
    BASIC = """<?xml version="1.0"?>
<con:soapui-project name="B" xmlns:con="http://eviware.com/soapui/config">
 <con:interface name="S" definition="http://s.local/s.asmx?wsdl">
  <con:operation name="GetA"><con:call name="Request 1">
    <con:endpoint>https://s.local/services/Svc.HttpsSoap11Endpoint</con:endpoint>
    <con:request><![CDATA[<s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/"><s:Body><GetA xmlns="http://tempuri.org/"><x>1</x></GetA></s:Body></s:Envelope>]]></con:request>
    <con:credentials><con:username>svc-user</con:username><con:password> p@ss </con:password><con:authType>Basic</con:authType></con:credentials>
  </con:call></con:operation>
 </con:interface>
</con:soapui-project>"""

    def test_basic_user_and_password_are_read_with_their_spaces(self):
        op = t.parse_soapui_project(self.BASIC).operations[0]
        self.assertTrue(op.auth_basic)
        self.assertEqual((op.username, op.password), ("svc-user", " p@ss "))

    def test_user_name_without_basic_authentication_is_not_used(self):
        text = self.BASIC.replace("<con:authType>Basic</con:authType>", "<con:authType>No Authorization</con:authType>")
        op = t.parse_soapui_project(text).operations[0]
        self.assertFalse(op.auth_basic)
        self.assertEqual(op.username, "")


class RestProjectTests(unittest.TestCase):
    def test_rest_method_keeps_verb_path_endpoint_and_credentials(self):
        project = t.parse_soapui_project(REST_PROJECT_WITH_AUTH)
        self.assertEqual(project.operations, ())
        rest = project.rest_operations[0]
        self.assertEqual((rest.verb, rest.path, rest.endpoint), ("POST", "/items/1", "https://rest.local"))
        self.assertEqual((rest.username, rest.password), ("user1", " p w "))  # the password's spaces are kept
        self.assertEqual(rest.body, '{"code": "1"}')
        self.assertEqual(rest.media_type, "application/json")


class ExportFormatTests(unittest.TestCase):
    def document(self, **changes):
        base = {"format": t.FORMAT, "version": t.VERSION, "bundles": [],
                "services": [{"endpoint": "http://s.local/x", "methods": [{"operation": "Op"}]}]}
        base.update(changes)
        return base

    def test_accepts_this_applications_export(self):
        t.check_app_document(self.document())

    def test_refuses_other_format_and_versions(self):
        with self.assertRaises(t.TransferError) as raised:
            t.check_app_document({"format": "other", "version": 1})
        self.assertEqual(raised.exception.code, "import_not_app")
        with self.assertRaises(t.TransferError) as raised:
            t.check_app_document(self.document(version=2))
        self.assertEqual(raised.exception.code, "import_version")

    def test_refuses_services_without_endpoint_or_operation(self):
        with self.assertRaises(t.TransferError):
            t.check_app_document(self.document(services=[{"endpoint": "", "methods": []}]))
        with self.assertRaises(t.TransferError):
            t.check_app_document(self.document(services=[{"endpoint": "http://s", "methods": [{"title": "x"}]}]))

    def test_bundle_filter_keeps_one_service_and_one_method(self):
        bundle = {"id": "b", "title": "T", "services": [
            {"endpoint": "http://s.local/x", "methods": [{"operation": "A"}, {"operation": "B"}]},
            {"endpoint": "http://other.local", "methods": [{"operation": "A"}]},
        ]}
        part = t.filter_bundle(bundle, "http://s.local/x", "B")
        self.assertEqual(len(part["services"]), 1)
        self.assertEqual([m["operation"] for m in part["services"][0]["methods"]], ["B"])
        self.assertIsNone(t.filter_bundle(bundle, "http://missing.local", None))


if __name__ == "__main__":
    unittest.main()
