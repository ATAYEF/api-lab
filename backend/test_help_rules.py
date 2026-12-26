import io
import unittest
import zipfile
from pathlib import Path

from backend import help_docx, help_rules, wsdl_rules
from backend.help_store import HelpStore
from backend.profile_rules import parse_profile
from backend.wsdl_rules import OutputNode



def producers_wsdl() -> str:
    return """<?xml version="1.0" encoding="utf-8"?>
<definitions xmlns="http://schemas.xmlsoap.org/wsdl/" xmlns:soap="http://schemas.xmlsoap.org/wsdl/soap/" xmlns:tns="http://tempuri.org/" xmlns:s="http://www.w3.org/2001/XMLSchema" targetNamespace="http://tempuri.org/">
  <types><s:schema elementFormDefault="qualified" targetNamespace="http://tempuri.org/">
    <s:element name="Op"><s:complexType><s:sequence><s:element minOccurs="0" name="x" type="s:string" /></s:sequence></s:complexType></s:element>
    <s:element name="OpResponse"><s:complexType><s:sequence><s:element minOccurs="0" name="OpResult" type="tns:Result" /></s:sequence></s:complexType></s:element>
    <s:complexType name="Result"><s:sequence>
      <s:element minOccurs="0" name="Items" type="tns:ArrayOfItem" />
      <s:element minOccurs="1" name="Count" type="s:int" />
    </s:sequence></s:complexType>
    <s:complexType name="ArrayOfItem"><s:sequence>
      <s:element minOccurs="0" maxOccurs="unbounded" name="Item" type="tns:Item" />
    </s:sequence></s:complexType>
    <s:complexType name="Item"><s:sequence>
      <s:element minOccurs="0" name="Code" type="s:string" />
      <s:element minOccurs="0" name="Active" type="s:boolean" />
    </s:sequence></s:complexType>
  </s:schema></types>
  <message name="In"><part name="parameters" element="tns:Op" /></message>
  <message name="Out"><part name="parameters" element="tns:OpResponse" /></message>
  <portType name="P"><operation name="Op"><input message="tns:In" /><output message="tns:Out" /></operation></portType>
  <binding name="B" type="tns:P"><soap:binding transport="http://schemas.xmlsoap.org/soap/http" />
    <operation name="Op"><soap:operation soapAction="http://tempuri.org/Op" style="document" /></operation></binding>
  <service name="S"><port name="SP" binding="tns:B"><soap:address location="https://example.local/s.asmx" /></port></service>
</definitions>"""


def profile():
    return parse_profile({
        "id": "p", "title": "Op", "operation": "Op", "endpoint": "https://example.local/s.asmx", "service": "سرویس",
        "soap_version": "1.1", "namespace": "http://tempuri.org/", "soap_action": "",
        "auth": {"type": "none"}, "credentials": {"username_label": "u", "password_label": "p"},
        "run_settings": [{"name": "size", "label": "اندازه", "type": "integer", "default": "5"}],
        "columns": [{"name": "x", "type": "national_code", "required": True, "unique": False},
                    {"name": "n", "type": "positive_integer", "required": False, "unique": False}],
        "body": [{"element": "x", "source": "column", "ref": "x"}],
        "result": {"code_element": "ResultCode", "success_value": "0", "message_element": "", "detail_element": ""},
    })


class WsdlOutputTreeTests(unittest.TestCase):
    def test_nested_structure_follows_the_schema(self):
        tree = wsdl_rules.parse_wsdl(producers_wsdl()).operations[0].output_tree
        self.assertEqual(len(tree), 1)
        root = tree[0]
        self.assertEqual(root.name, "OpResponse")
        result = root.children[0]
        self.assertEqual([child.name for child in result.children], ["Items", "Count"])
        items = result.children[0]
        self.assertEqual(items.children[0].name, "Item")
        self.assertTrue(items.children[0].array)
        self.assertEqual([child.name for child in items.children[0].children], ["Code", "Active"])
        self.assertEqual(result.children[1].xsd_type, "int")

    def test_output_names_are_still_listed(self):
        operation = wsdl_rules.parse_wsdl(producers_wsdl()).operations[0]
        self.assertIn("Code", operation.output_names)


class HelpRulesTests(unittest.TestCase):
    def test_type_labels_read_in_persian(self):
        self.assertEqual(help_rules.simple_type_label("int"), "عددی")
        self.assertEqual(help_rules.simple_type_label("boolean"), "بولین")
        self.assertEqual(help_rules.simple_type_label("dateTime"), "تاریخ/زمان")
        self.assertEqual(help_rules.simple_type_label("string"), "رشته‌ای")
        self.assertEqual(help_rules.output_type_label(OutputNode("A", "X", True, False)), "ابجکت")
        self.assertEqual(help_rules.output_type_label(OutputNode("A", "X", True, True)), "ابجکت/لیست")
        self.assertEqual(help_rules.output_type_label(OutputNode("A", "int", False, True)), "لیست عددی")

    def test_structure_lines_match_the_sample_tree(self):
        tree = (OutputNode("R", "anyType", True, False, (
            OutputNode("Res", "T", True, False, (OutputNode("A", "string", False, False), OutputNode("B", "int", False, False))),
        )),)
        self.assertEqual(help_rules.structure_lines(tree), [
            "R", "└── Res", "    ├── A", "    └── B",
        ])

    def test_saved_texts_are_cleaned_and_limited(self):
        cleaned = help_rules.clean_help({
            "service": {"title": "  نام   سرویس  ", "description": "خط اول\nخط دوم  "},
            "inputs": {"x": {"label": "  برچسب  ", "description": "ت"}},
            "outputs": {"R/A": "شرح", "R/B": "   "},
            "codes": [{"code": "0", "message": "ok"}, {"code": "  ", "message": "no code"}, {"code": "1", "message": ""}],
        })
        self.assertEqual(cleaned["service"]["title"], "نام سرویس")
        self.assertEqual(cleaned["service"]["description"], "خط اول\nخط دوم")
        self.assertEqual(cleaned["inputs"]["x"]["label"], "برچسب")
        self.assertEqual(cleaned["outputs"], {"R/A": "شرح"})  # empty descriptions are not kept
        self.assertEqual(cleaned["codes"], [{"code": "0", "message": "ok"}, {"code": "1", "message": ""}])

    def test_wrong_shapes_are_refused(self):
        bad = [
            "text",
            {"service": "x"},
            {"inputs": []},
            {"outputs": {"a": 5}},
            {"codes": [1]},
            {"codes": [{"code": ["list"]}]},
        ]
        for payload in bad:
            with self.subTest(payload=payload), self.assertRaises(help_rules.HelpError):
                help_rules.clean_help(payload)

    def test_stored_structure_round_trips_and_bad_data_is_refused(self):
        tree = wsdl_rules.parse_wsdl(producers_wsdl()).operations[0].output_tree
        self.assertEqual(help_rules.tree_from_dicts(help_rules.tree_to_dicts(tree)), tree)
        with self.assertRaises(help_rules.HelpError):
            help_rules.tree_from_dicts([{"name": "", "type": "x", "complex": False, "array": False}])
        with self.assertRaises(help_rules.HelpError):
            help_rules.tree_from_dicts("not a list")

    def test_document_uses_saved_texts_and_default_result_code(self):
        tree = wsdl_rules.parse_wsdl(producers_wsdl()).operations[0].output_tree
        model = help_rules.build_document(
            profile(),
            {"title": "سرویس نمونه", "description": "شرح"},
            {"inputs": {"x": {"label": "کد ملی", "description": ""}}, "outputs": {"OpResponse/OpResult/Count": "تعداد"}, "codes": []},
            tree,
        )
        self.assertEqual(model["heading"], "راهنمای سرویس سرویس نمونه")
        names = [row["name"] for row in model["inputs"]]
        self.assertEqual(names, ["x", "n", "size"])
        self.assertTrue(model["inputs"][0]["required"])
        self.assertEqual(model["inputs"][2]["label"], "اندازه")  # run settings fall back to the profile label
        self.assertEqual(model["codes"], [{"code": "0", "message": "اجرای موفق"}])
        count_row = next(row for section in model["sections"] for row in section["rows"] if row["name"] == "Count")
        self.assertEqual(count_row["description"], "تعداد")

    def test_document_without_structure_says_so(self):
        model = help_rules.build_document(profile(), {}, {}, None)
        self.assertTrue(model["tree_missing"])
        self.assertEqual(model["sections"], [])


class HelpDocxTests(unittest.TestCase):
    def model(self, **overrides):
        base = {
            "heading": "راهنمای سرویس تست & <نمونه>", "endpoint": "https://e.local/s", "operation": "Op",
            "service_description": "شرح", "inputs": [{"name": "x", "label": "برچسب", "type": "رشته‌ای", "required": True, "description": ""}],
            "tree_missing": False, "structure": ["R", "└── A"],
            "sections": [{"title": "اطلاعات", "rows": [{"name": "A", "type": "عددی", "description": "توضیح"}]}],
            "codes": [{"code": "0", "message": "اجرای موفق"}],
        }
        base.update(overrides)
        return base

    def test_package_has_the_parts_word_needs(self):
        data = help_docx.build_docx(self.model())
        with zipfile.ZipFile(io.BytesIO(data)) as package:
            names = set(package.namelist())
            self.assertTrue({"[Content_Types].xml", "_rels/.rels", "word/document.xml", "word/styles.xml"} <= names)
            document = package.read("word/document.xml").decode("utf-8")
        self.assertIn('w:pgSz w:w="12240" w:h="15840"', document)
        self.assertIn("&amp;", document)  # user text is escaped
        self.assertIn("&lt;نمونه&gt;", document)
        self.assertIn("196B24", document)  # the sample's table colour

    def test_required_fields_get_a_red_star_and_persian_is_right_to_left(self):
        document = zipfile.ZipFile(io.BytesIO(help_docx.build_docx(self.model()))).read("word/document.xml").decode("utf-8")
        self.assertIn(f'<w:color w:val="{help_docx.RED}"/>', document)
        self.assertIn("<w:rtl/>", document)

    def test_empty_inputs_and_missing_structure_are_written_as_text(self):
        model = self.model(inputs=[], tree_missing=True, structure=[], sections=[], codes=[])
        document = zipfile.ZipFile(io.BytesIO(help_docx.build_docx(model))).read("word/document.xml").decode("utf-8")
        self.assertIn("این متد ورودی ندارد.", document)
        self.assertIn("ساختار خروجی هنوز خوانده نشده است", document)
        self.assertIn("کدی برای این متد ثبت نشده است.", document)


class HelpStoreTests(unittest.TestCase):
    def setUp(self):
        import tempfile
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "help.json"
        self.store = HelpStore(self.path)

    def tearDown(self):
        self._dir.cleanup()

    def test_save_and_read_back(self):
        self.store.save("https://e.local/s", "Op", {"title": "t", "description": "d"},
                        {"inputs": {"x": {"label": "l", "description": ""}}, "outputs": {}, "codes": []},
                        [{"name": "R", "type": "anyType", "complex": True, "array": False, "children": []}])
        self.assertEqual(self.store.service_help("https://e.local/s"), {"title": "t", "description": "d"})
        method = self.store.method_help("https://e.local/s", "Op")
        self.assertEqual(method["inputs"]["x"]["label"], "l")
        self.assertEqual(method["tree"][0]["name"], "R")

    def test_saving_without_a_new_structure_keeps_the_old_one(self):
        self.store.save("e", "Op", {"title": "", "description": ""}, {"inputs": {}, "outputs": {}, "codes": []}, [{"name": "R"}])
        self.store.save("e", "Op", {"title": "", "description": ""}, {"inputs": {}, "outputs": {}, "codes": []}, None)
        self.assertEqual(self.store.method_help("e", "Op")["tree"], [{"name": "R"}])

    def test_unreadable_file_is_moved_aside(self):
        self.path.write_text("{broken", encoding="utf-8")
        self.assertEqual(self.store.method_help("e", "Op")["inputs"], {})
        self.assertTrue((Path(self._dir.name) / "help.damaged.json").exists())


if __name__ == "__main__":
    unittest.main()
