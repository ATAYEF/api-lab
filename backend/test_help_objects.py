import unittest
from types import SimpleNamespace

from backend import help_rules
from backend.profile_rules import ServiceProfile, Column


def leaf(name, required=True, array=False):
    return SimpleNamespace(name=name, xsd_type="string", complex=False, array=array, required=required, children=())


def obj(name, children, required=True):
    return SimpleNamespace(name=name, xsd_type="Obj", complex=True, array=False, required=required, children=tuple(children))


class ObjectRowsTests(unittest.TestCase):
    def test_a_wsdl_object_is_listed_before_its_fields_with_depth(self):
        operation = SimpleNamespace(fields=(
            leaf("username", required=False),
            obj("request", (leaf("ActivityType"), obj("Ids", (leaf("arr", array=True),)))),
        ))
        rows = [(row["name"], row["parent"], row["depth"]) for row in help_rules.fields_from_wsdl(operation)]
        self.assertEqual(rows, [
            ("username", False, 0),
            ("request", True, 0),
            ("request.ActivityType", False, 1),
            ("request.Ids", True, 1),
            ("request.Ids.arr", False, 2),
        ])

    def test_a_profile_column_gets_its_object_listed_above_it(self):
        profile = SimpleNamespace(
            columns=[Column(name="request.ActivityType", type="positive_integer", required=True, unique=False)],
            run_settings=[],
        )
        rows = [(row["name"], row["parent"], row["depth"]) for row in help_rules.fields_from_profile(profile)]
        self.assertEqual(rows, [("request", True, 0), ("request.ActivityType", False, 1)])


class RequiredChoiceTests(unittest.TestCase):
    def test_the_user_choice_overrides_the_wsdl_flag(self):
        fields = [{"name": "username", "type": "رشته‌ای", "required": True, "label": "", "parent": False, "depth": 0}]
        model = help_rules.build_document_from_fields(
            endpoint="https://x.local/s", operation="Op", title="S", fields=fields,
            service={"title": "", "description": ""},
            method={"inputs": {"username": {"label": "", "description": "", "required": False}}, "outputs": {}, "codes": []},
            tree=None, default_code="")
        self.assertFalse(model["inputs"][0]["required"])

    def test_without_a_choice_the_flag_of_the_source_is_used(self):
        fields = [{"name": "username", "type": "رشته‌ای", "required": True, "label": "", "parent": False, "depth": 0}]
        model = help_rules.build_document_from_fields(
            endpoint="https://x.local/s", operation="Op", title="S", fields=fields,
            service={"title": "", "description": ""}, method={"inputs": {}, "outputs": {}, "codes": []},
            tree=None, default_code="")
        self.assertTrue(model["inputs"][0]["required"])

    def test_the_saved_choice_is_kept_as_a_boolean(self):
        cleaned = help_rules.clean_help({"inputs": {"a": {"label": "x", "required": True}, "b": {"required": "yes"}}})
        self.assertEqual(cleaned["inputs"]["a"]["required"], True)
        self.assertNotIn("required", cleaned["inputs"]["b"])


if __name__ == "__main__":
    unittest.main()
