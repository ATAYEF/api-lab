import base64
import json
import tempfile
import unittest
from pathlib import Path

from backend import form_profile_rules as rules
from backend import secret_box
from backend.form_profile_rules import FormProfileError
from backend.form_profile_store import FormProfileStore
from backend.rest_rules import SECRET_MASK


class _ReversibleBox:
    """A test box that is clearly not plain text: the stored bytes must not show the secret."""

    scheme = "test"

    def seal(self, data: bytes) -> bytes:
        return base64.b64encode(data[::-1])

    def open(self, blob: bytes) -> bytes:
        return base64.b64decode(blob)[::-1]


def _soap_form(**overrides):
    base = {
        "endpoint": "https://host/Service.asmx",
        "authType": "http_basic",
        "transportUser": "user1",
        "transportPassword": "pw-secret-1",
        "timeout": "45",
        "runtimeHeaders": [{"name": "X-Quota", "value": "q1", "secret": False},
                           {"name": "X-Key", "value": "key-secret", "secret": True}],
        "operation": "GetQuota",
        "constants": {"ProductCode": "A1", "request.Activity": "", "CompanyId": "123"},
        "draftHeaders": [{"name": "X-Token", "value": "tok-secret", "secret": False}],
        "mode": "manual",
        "unknown": "dropped",
    }
    base.update(overrides)
    return base


def _rest_form(**overrides):
    base = {
        "title": "لیست کاربران",
        "definition": {
            "verb": "POST",
            "path": "https://api.example.com/users/{{ID}}",
            "query_params": [{"name": "page", "value": "2"}],
            "headers": [{"name": "Authorization", "value": "Bearer abc-secret"},
                        {"name": "Accept", "value": "application/json"}],
            "body": {"mode": "json", "text": "{\"a\": 1}", "params": []},
            "auth": {"type": "basic", "username": "u", "password": "p-secret"},
            "result": {"status_min": 200, "status_max": 299,
                       "fields": [{"path": "data.errorCode", "op": "eq", "value": "0"}]},
        },
    }
    base.update(overrides)
    return base


class NormalizeTests(unittest.TestCase):
    def test_soap_unknown_keys_are_dropped_and_types_kept(self):
        state = rules.normalize_state(rules.SOAP, _soap_form())
        self.assertNotIn("unknown", state)
        self.assertEqual(state["timeout"], "45")
        self.assertEqual(state["authType"], "http_basic")
        self.assertEqual(state["mode"], "manual")

    def test_soap_bad_auth_and_mode_fall_back(self):
        state = rules.normalize_state(rules.SOAP, _soap_form(authType="weird", mode="other"))
        self.assertEqual(state["authType"], "none")
        self.assertEqual(state["mode"], "manual")

    def test_non_dict_state_is_rejected(self):
        with self.assertRaises(FormProfileError):
            rules.normalize_state(rules.REST, ["not", "a", "dict"])

    def test_too_many_header_rows_is_rejected(self):
        headers = [{"name": f"h{i}", "value": "v"} for i in range(rules.MAX_ITEMS + 1)]
        with self.assertRaises(FormProfileError):
            rules.normalize_state(rules.SOAP, _soap_form(runtimeHeaders=headers))

    def test_empty_states_are_blank_and_valid(self):
        soap = rules.empty_state(rules.SOAP)
        self.assertEqual(soap["endpoint"], "")
        self.assertEqual(soap["operation"], "")
        rest = rules.empty_state(rules.REST)
        self.assertEqual(rest["definition"]["verb"], "GET")
        self.assertEqual(rest["definition"]["auth"]["type"], "none")

    def test_clean_name_rules(self):
        self.assertEqual(rules.clean_name("  سهمیه  "), "سهمیه")
        for bad in ("", "   ", "x" * (rules.MAX_NAME + 1), "a\u0007b"):
            with self.assertRaises(FormProfileError):
                rules.clean_name(bad)

    def test_persian_half_space_is_a_valid_name_character(self):
        self.assertEqual(rules.clean_name("سهمیه\u200cویرایش‌شده"), "سهمیه\u200cویرایش‌شده")

    def test_control_characters_are_rejected_in_names(self):
        for bad in ("a\u202eb", "a\u0000b", "a\nb"):
            with self.assertRaises(FormProfileError):
                rules.clean_name(bad)

    def test_unknown_kind_is_rejected(self):
        with self.assertRaises(FormProfileError):
            rules.clean_kind("graphql")


class SplitMergeTests(unittest.TestCase):
    def test_soap_secrets_leave_the_public_state(self):
        state = rules.normalize_state(rules.SOAP, _soap_form())
        public, secrets = rules.split(rules.SOAP, state, {})
        self.assertEqual(public["transportPassword"], "")
        self.assertEqual(public["runtimeHeaders"][1]["value"], "")
        self.assertEqual(public["draftHeaders"][0]["value"], "")  # X-Token is sensitive by its name
        self.assertEqual(public["runtimeHeaders"][0]["value"], "q1")  # plain header stays readable
        self.assertEqual(secrets["soap.password"], "pw-secret-1")
        self.assertEqual(secrets["soap.runtime.1"], "key-secret")
        self.assertEqual(secrets["soap.draft.0"], "tok-secret")

    def test_soap_round_trip_restores_every_value(self):
        state = rules.normalize_state(rules.SOAP, _soap_form())
        public, secrets = rules.split(rules.SOAP, state, {})
        self.assertEqual(rules.merge(rules.SOAP, public, secrets), state)

    def test_rest_secrets_and_sensitive_headers_are_split(self):
        state = rules.normalize_state(rules.REST, _rest_form())
        public, secrets = rules.split(rules.REST, state, {})
        self.assertEqual(public["definition"]["auth"]["password"], "")
        self.assertEqual(public["definition"]["headers"][0]["value"], "")  # Authorization
        self.assertEqual(public["definition"]["headers"][1]["value"], "application/json")
        self.assertEqual(secrets["rest.auth.password"], "p-secret")
        self.assertEqual(secrets["rest.headers.0"], "Bearer abc-secret")
        self.assertNotIn("rest.headers.1", secrets)

    def test_rest_round_trip_restores_every_value(self):
        state = rules.normalize_state(rules.REST, _rest_form())
        public, secrets = rules.split(rules.REST, state, {})
        self.assertEqual(rules.merge(rules.REST, public, secrets), state)

    def test_mask_keeps_the_previously_stored_secret(self):
        state = rules.normalize_state(rules.REST, _rest_form())
        state["definition"]["auth"]["password"] = SECRET_MASK
        public, secrets = rules.split(rules.REST, state, {"rest.auth.password": "old-password"})
        self.assertEqual(secrets["rest.auth.password"], "old-password")
        self.assertEqual(public["definition"]["auth"]["password"], "")


class StoreTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.path = Path(self._dir.name) / "form_profiles.json"
        self.store = FormProfileStore(self.path, box=_ReversibleBox())

    def tearDown(self):
        self._dir.cleanup()

    def test_new_profile_is_blank_and_listed_by_kind(self):
        created = self.store.create(rules.SOAP, "سهمیه")
        self.store.create(rules.REST, "کاربران")
        self.assertEqual(self.store.list(rules.SOAP), [{"id": created["id"], "name": "سهمیه", "avatar": "user"}])
        loaded = self.store.get(created["id"])
        self.assertEqual(loaded["state"]["endpoint"], "")
        self.assertEqual(loaded["kind"], rules.SOAP)

    def test_save_then_get_returns_the_full_state(self):
        profile = self.store.create(rules.SOAP, "p1")
        self.store.save(profile["id"], _soap_form())
        loaded = self.store.get(profile["id"])
        self.assertEqual(loaded["state"]["transportPassword"], "pw-secret-1")
        self.assertEqual(loaded["state"]["runtimeHeaders"][1]["value"], "key-secret")
        self.assertEqual(loaded["state"]["constants"]["ProductCode"], "A1")

    def test_secrets_never_appear_in_the_file_in_clear_text(self):
        profile = self.store.create(rules.SOAP, "p1")
        self.store.save(profile["id"], _soap_form())
        text = self.path.read_text(encoding="utf-8")
        for secret in ("pw-secret-1", "key-secret", "tok-secret"):
            self.assertNotIn(secret, text)

    def test_list_never_returns_secrets(self):
        profile = self.store.create(rules.SOAP, "p1")
        self.store.save(profile["id"], _soap_form())
        self.assertEqual(set(self.store.list(rules.SOAP)[0]), {"id", "name", "avatar"})

    def test_profiles_are_independent(self):
        first = self.store.create(rules.SOAP, "first")
        second = self.store.create(rules.SOAP, "second")
        self.store.save(first["id"], _soap_form(constants={"ProductCode": "ONE"}))
        self.store.save(second["id"], _soap_form(constants={"ProductCode": "TWO"}))
        self.store.save(first["id"], _soap_form(constants={"ProductCode": "ONE-CHANGED"}))
        self.assertEqual(self.store.get(second["id"])["state"]["constants"]["ProductCode"], "TWO")

    def test_names_are_unique_ignoring_case(self):
        self.store.create(rules.SOAP, "Quota")
        with self.assertRaises(FormProfileError) as raised:
            self.store.create(rules.SOAP, "quota")
        self.assertEqual(raised.exception.code, "form_profile_name_taken")
        with self.assertRaises(FormProfileError):
            self.store.create(rules.REST, "QUOTA")  # one profile serves SOAP and REST, so the name is taken for both

    def test_rename_keeps_the_name_of_the_same_profile_allowed(self):
        profile = self.store.create(rules.SOAP, "old")
        self.assertEqual(self.store.rename(profile["id"], "OLD")["name"], "OLD")
        other = self.store.create(rules.SOAP, "other")
        with self.assertRaises(FormProfileError):
            self.store.rename(other["id"], "old")

    def test_delete_removes_the_profile_and_its_secrets(self):
        profile = self.store.create(rules.SOAP, "p1")
        self.store.save(profile["id"], _soap_form())
        self.store.delete(profile["id"])
        self.assertEqual(self.store.list(rules.SOAP), [])
        self.assertNotIn("pw-secret-1", self.path.read_text(encoding="utf-8"))

    def test_unknown_profile_is_not_found(self):
        with self.assertRaises(FormProfileError) as raised:
            self.store.get("missing")
        self.assertEqual(raised.exception.code, "form_profile_not_found")

    def test_sealed_on_another_scheme_is_reported_not_read(self):
        profile = self.store.create(rules.SOAP, "p1")
        self.store.save(profile["id"], _soap_form())
        data = json.loads(self.path.read_text(encoding="utf-8"))
        data["profiles"][0]["slots"]["soap"]["scheme"] = "dpapi"
        self.path.write_text(json.dumps(data), encoding="utf-8")
        with self.assertRaises(FormProfileError) as raised:
            self.store.get(profile["id"])
        self.assertEqual(raised.exception.code, "secret_unavailable")

    def test_one_profile_keeps_a_state_for_each_form(self):
        profile = self.store.create(None, "both")
        self.store.save_many(profile["id"], {"soap": _soap_form(), "rest": _rest_form()})
        everything = self.store.get_all(profile["id"])
        self.assertEqual(everything["states"]["rest"]["definition"]["path"], "https://api.example.com/users/{{ID}}")
        self.assertEqual(everything["states"]["soap"]["endpoint"], _soap_form()["endpoint"])
        self.assertEqual([item["name"] for item in self.store.list()], ["both"])
        self.assertEqual([item["name"] for item in self.store.list(rules.REST)], ["both"])

    def test_a_form_that_was_never_saved_is_blank(self):
        profile = self.store.create(rules.SOAP, "only soap")
        self.assertEqual(self.store.list(rules.REST), [])
        self.assertEqual(self.store.get_all(profile["id"])["states"]["rest"], rules.empty_state(rules.REST))

    def test_version_one_file_becomes_one_profile_per_name(self):
        old = [
            {"id": "a", "kind": "soap", "name": "Main", "avatar": "user", "state": rules.empty_state(rules.SOAP),
             "secrets": None, "scheme": "plain"},
            {"id": "b", "kind": "rest", "name": "main", "avatar": "user", "state": rules.empty_state(rules.REST),
             "secrets": None, "scheme": "plain"},
            {"id": "c", "kind": "rest", "name": "Other", "state": rules.empty_state(rules.REST), "secrets": None},
        ]
        self.path.write_text(json.dumps({"version": 1, "profiles": old}), encoding="utf-8")
        self.assertEqual([item["name"] for item in self.store.list()], ["Main", "Other"])
        merged = self.store.get_all("a")
        self.assertEqual(set(merged["states"]), {"soap", "rest"})
        self.store.rename("a", "Main 2")  # a write keeps everything and moves the file to version 2
        self.assertEqual(json.loads(self.path.read_text(encoding="utf-8"))["version"], 2)
        self.assertEqual(len(self.store.list()), 2)

    def test_free_name_adds_a_number_when_the_name_is_taken(self):
        self.store.create(None, "Backup")
        self.assertEqual(self.store.free_name("backup"), "backup (2)")
        self.store.create(None, "backup (2)")
        self.assertEqual(self.store.free_name("Backup"), "Backup (3)")

    def test_broken_file_is_reported_and_not_overwritten(self):
        self.path.write_text("{not json", encoding="utf-8")
        with self.assertRaises(FormProfileError) as raised:
            self.store.list(rules.SOAP)
        self.assertEqual(raised.exception.code, "form_profile_store_broken")
        self.assertEqual(self.path.read_text(encoding="utf-8"), "{not json")

    def test_plain_box_round_trip_on_this_system(self):
        store = FormProfileStore(self.path, box=secret_box.PlainBox())
        profile = store.create(rules.REST, "r1")
        store.save(profile["id"], _rest_form())
        self.assertEqual(store.get(profile["id"])["state"]["definition"]["auth"]["password"], "p-secret")


class SecretBoxTests(unittest.TestCase):
    def test_base64_helpers_reject_garbage(self):
        with self.assertRaises(secret_box.SecretError):
            secret_box.decode("not base64 !!")

    def test_default_box_is_plain_off_windows(self):
        import sys

        box = secret_box.default_box()
        if sys.platform != "win32":
            self.assertIsInstance(box, secret_box.PlainBox)


if __name__ == "__main__":
    unittest.main()
