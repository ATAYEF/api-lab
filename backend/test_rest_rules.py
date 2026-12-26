"""Unit tests for the pure REST rules: validation, request building, evaluation, migration."""

import unittest

from backend import rest_rules


def legacy_method(**overrides):
    base = {
        "operation": "GetUser", "title": "Get User", "kind": "rest",
        "verb": "POST", "path": "api/users", "body": '{"id": 1}',
        "media_type": "application/json", "rest_username": "user", "rest_password": "pw",
    }
    base.update(overrides)
    return base


class NormalizeDefinitionTests(unittest.TestCase):
    def test_minimal_definition_gets_defaults(self):
        clean = rest_rules.normalize_definition({"verb": "get", "path": "https://x.y/api"})
        self.assertEqual(clean["verb"], "GET")
        self.assertEqual(clean["query_params"], [])
        self.assertEqual(clean["headers"], [])
        self.assertEqual(clean["body"]["mode"], "none")
        self.assertEqual(clean["auth"]["type"], "none")
        self.assertEqual(clean["result"]["status_min"], 200)
        self.assertEqual(clean["result"]["status_max"], 299)

    def test_bad_verb_is_rejected(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition({"verb": "STEAL", "path": "https://x.y"})
        self.assertEqual(caught.exception.code, "rest_verb_invalid")

    def test_control_characters_in_path_are_rejected(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition({"verb": "GET", "path": "https://x.y/\x00"})
        self.assertEqual(caught.exception.code, "rest_url_invalid")

    def test_reserved_header_is_rejected(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition({"verb": "GET", "path": "x", "headers": [{"name": "Host", "value": "y"}]})
        self.assertEqual(caught.exception.code, "rest_header_reserved")

    def test_invalid_json_body_is_rejected(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition({"verb": "POST", "path": "x", "body": {"mode": "json", "text": "{bad"}})
        self.assertEqual(caught.exception.code, "rest_body_invalid")

    def test_valid_json_body_passes(self):
        clean = rest_rules.normalize_definition(
            {"verb": "POST", "path": "x", "body": {"mode": "json", "text": "{\"a\": 1}"}}
        )
        self.assertEqual(clean["body"]["text"], '{"a": 1}')

    def test_bad_auth_type_is_rejected(self):
        with self.assertRaises(rest_rules.RestRuleError):
            rest_rules.normalize_definition({"verb": "GET", "path": "x", "auth": {"type": "digest"}})

    def test_apikey_auth_needs_a_header_name(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition(
                {"verb": "GET", "path": "x", "auth": {"type": "apikey", "header_name": "", "header_value": "v"}}
            )
        self.assertEqual(caught.exception.code, "rest_header_reserved")

    def test_empty_pair_rows_are_dropped(self):
        clean = rest_rules.normalize_definition(
            {"verb": "GET", "path": "x", "query_params": [{"name": " ", "value": "1"}, {"name": "q", "value": "2"}]}
        )
        self.assertEqual(clean["query_params"], [{"name": "q", "value": "2"}])

    def test_result_rules_are_validated(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition(
                {"verb": "GET", "path": "x", "result": {"fields": [{"path": "a", "op": "regex", "value": "1"}]}}
            )
        self.assertEqual(caught.exception.code, "rest_result_invalid")


class BuildRequestTests(unittest.TestCase):
    def test_path_joins_the_endpoint_and_query_params_are_encoded(self):
        request = rest_rules.build_request(
            "https://api.example.com/", {"verb": "GET", "path": "/users", "query_params": [{"name": "q", "value": "علی"}]}
        )
        self.assertEqual(request.verb, "GET")
        self.assertIn("https://api.example.com/users?", request.url)
        self.assertIn("q=", request.url)
        self.assertIsNone(request.data)

    def test_full_url_path_wins_over_endpoint(self):
        request = rest_rules.build_request("https://api.example.com", {"verb": "GET", "path": "https://other.x/a"})
        self.assertEqual(request.url, "https://other.x/a")

    def test_base_url_overrides_endpoint(self):
        request = rest_rules.build_request("https://api.example.com", {"verb": "GET", "path": "a", "base_url": "https://b.x"})
        self.assertEqual(request.url, "https://b.x/a")

    def test_basic_auth_header(self):
        request = rest_rules.build_request(
            "https://x.y", {"verb": "GET", "path": "a", "auth": {"type": "basic", "username": "u", "password": "p"}}
        )
        self.assertEqual(request.headers["Authorization"], "Basic dTpw")

    def test_bearer_and_apikey_auth_headers(self):
        bearer = rest_rules.build_request("https://x.y", {"verb": "GET", "path": "a", "auth": {"type": "bearer", "token": "t1"}})
        self.assertEqual(bearer.headers["Authorization"], "Bearer t1")
        key = rest_rules.build_request(
            "https://x.y", {"verb": "GET", "path": "a", "auth": {"type": "apikey", "header_name": "X-Key", "header_value": "v"}}
        )
        self.assertEqual(key.headers["X-Key"], "v")

    def test_reserved_headers_are_never_sent(self):
        request = rest_rules.build_request(
            "https://x.y",
            {"verb": "GET", "path": "a", "headers": [{"name": "Host", "value": "nope"}, {"name": "X-Trace", "value": "1"}]},
        )
        self.assertNotIn("Host", request.headers)
        self.assertEqual(request.headers["X-Trace"], "1")

    def test_json_body_sets_content_type_and_data(self):
        request = rest_rules.build_request(
            "https://x.y", {"verb": "POST", "path": "a", "body": {"mode": "json", "text": '{"a": 1}'}}
        )
        self.assertEqual(request.headers["Content-Type"], "application/json; charset=utf-8")
        self.assertEqual(request.data, '{"a": 1}')

    def test_form_body_is_urlencoded(self):
        request = rest_rules.build_request(
            "https://x.y", {"verb": "POST", "path": "a", "body": {"mode": "form", "params": [{"name": "n", "value": "v 1"}]}}
        )
        self.assertEqual(request.headers["Content-Type"], "application/x-www-form-urlencoded")
        self.assertEqual(request.data, "n=v+1")

    def test_get_never_carries_a_body(self):
        request = rest_rules.build_request(
            "https://x.y", {"verb": "GET", "path": "a", "body": {"mode": "json", "text": '{"a": 1}'}}
        )
        self.assertIsNone(request.data)
        self.assertNotIn("Content-Type", request.headers)

    def test_custom_content_type_header_wins_in_raw_mode(self):
        request = rest_rules.build_request(
            "https://x.y",
            {"verb": "POST", "path": "a", "body": {"mode": "raw", "text": "plain"},
             "headers": [{"name": "Content-Type", "value": "text/csv"}]},
        )
        self.assertEqual(request.headers["Content-Type"], "text/csv")
        self.assertEqual(request.data, "plain")


class EvaluateResponseTests(unittest.TestCase):
    def test_without_field_rules_2xx_is_success(self):
        outcome = rest_rules.evaluate_response(True, 204, "", {})
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.result_message, "HTTP 204")

    def test_custom_status_range(self):
        outcome = rest_rules.evaluate_response(True, 404, "", {"status_min": 404, "status_max": 404})
        self.assertTrue(outcome.success)

    def test_field_rule_eq(self):
        body = '{"data": {"errorCode": "0"}}'
        rules = {"fields": [{"path": "data.errorCode", "op": "eq", "value": "0"}]}
        outcome = rest_rules.evaluate_response(True, 200, body, rules)
        self.assertTrue(outcome.success)
        self.assertEqual(outcome.result_code, "0")

    def test_field_rule_fails_on_200_with_error_code(self):
        body = '{"data": {"errorCode": "E12"}}'
        rules = {"fields": [{"path": "data.errorCode", "op": "eq", "value": "0"}]}
        outcome = rest_rules.evaluate_response(True, 200, body, rules)
        self.assertFalse(outcome.success)
        self.assertIn("data.errorCode", outcome.result_message)

    def test_exists_and_contains_and_ne(self):
        body = '{"msg": "ok done", "n": 5}'
        outcome = rest_rules.evaluate_response(
            True, 200, body,
            {"fields": [
                {"path": "msg", "op": "contains", "value": "ok"},
                {"path": "missing", "op": "exists", "value": ""},
                {"path": "n", "op": "ne", "value": "6"},
            ]},
        )
        self.assertFalse(outcome.success)  # 'missing' does not exist
        self.assertEqual(outcome.matches[1].passed, False)
        self.assertEqual(outcome.matches[2].passed, True)

    def test_non_json_body_with_field_rules_fails(self):
        outcome = rest_rules.evaluate_response(True, 200, "<html>", {"fields": [{"path": "a", "op": "exists", "value": ""}]})
        self.assertFalse(outcome.success)

    def test_unsent_call_never_succeeds(self):
        outcome = rest_rules.evaluate_response(False, None, "", {"fields": []})
        self.assertFalse(outcome.success)

    def test_array_index_path(self):
        body = '{"items": [{"id": "a"}, {"id": "b"}]}'
        outcome = rest_rules.evaluate_response(True, 200, body, {"fields": [{"path": "items.1.id", "op": "eq", "value": "b"}]})
        self.assertTrue(outcome.success)


class ResolvePathTests(unittest.TestCase):
    def test_nested_and_missing(self):
        document = {"a": {"b": [10, {"c": "x"}]}}
        self.assertEqual(rest_rules.resolve_path(document, "a.b.1.c"), "x")
        self.assertEqual(rest_rules.resolve_path(document, "a.b.5"), rest_rules._MISSING)
        self.assertEqual(rest_rules.resolve_path(document, "a.z"), rest_rules._MISSING)

    def test_parse_json_never_raises(self):
        self.assertIsNone(rest_rules.parse_json(""))
        self.assertIsNone(rest_rules.parse_json("not json"))
        self.assertEqual(rest_rules.parse_json("[1, 2]"), [1, 2])


class MigrateLegacyTests(unittest.TestCase):
    def test_flat_record_becomes_structured(self):
        migrated = rest_rules.migrate_legacy(legacy_method())
        self.assertEqual(migrated["verb"], "POST")
        self.assertEqual(migrated["path"], "api/users")
        self.assertEqual(migrated["body"]["mode"], "json")
        self.assertEqual(migrated["body"]["text"], '{"id": 1}')
        self.assertEqual(migrated["auth"], {"type": "basic", "username": "user", "password": "pw"})
        self.assertNotIn("rest_password", migrated)
        self.assertFalse(migrated["read_only"])

    def test_get_is_marked_read_only(self):
        migrated = rest_rules.migrate_legacy(legacy_method(verb="GET", body=""))
        self.assertTrue(migrated["read_only"])
        self.assertEqual(migrated["body"]["mode"], "none")

    def test_structured_record_passes_through(self):
        structured = {
            "operation": "A", "kind": "rest", "verb": "GET", "path": "x",
            "auth": {"type": "none"}, "body": {"mode": "none", "text": "", "params": []},
        }
        migrated = rest_rules.migrate_legacy(structured)
        self.assertEqual(migrated["verb"], "GET")
        self.assertIn("result", migrated)
        self.assertIn("query_params", migrated)
        self.assertTrue(migrated["read_only"])

    def test_broken_data_never_raises(self):
        migrated = rest_rules.migrate_legacy({"kind": "rest", "verb": 7, "path": None, "body": None, "media_type": 9})
        self.assertEqual(migrated["verb"], "GET")
        self.assertEqual(migrated["body"]["mode"], "none")

    def test_non_rest_method_is_untouched(self):
        method = {"kind": "soap", "operation": "X"}
        self.assertEqual(rest_rules.migrate_legacy(method), method)

    def test_bookkeeping_fields_survive(self):
        migrated = rest_rules.migrate_legacy(legacy_method(manual={"at": "t", "values": {}}))
        self.assertEqual(migrated["manual"], {"at": "t", "values": {}})


class SafetyTests(unittest.TestCase):
    def test_only_http_and_https_urls_are_safe(self):
        self.assertTrue(rest_rules.is_safe_definition_url("https://x.y/a"))
        self.assertTrue(rest_rules.is_safe_definition_url("http://127.0.0.1:9/a"))
        self.assertFalse(rest_rules.is_safe_definition_url("file:///etc/passwd"))
        self.assertFalse(rest_rules.is_safe_definition_url("ftp://x.y"))
        self.assertFalse(rest_rules.is_safe_definition_url("not a url"))

    def test_secrets_are_masked(self):
        definition = rest_rules.normalize_definition({
            "verb": "GET", "path": "x",
            "auth": {"type": "basic", "username": "u", "password": "secret"},
        })
        clean = rest_rules.strip_secrets(definition)
        self.assertEqual(clean["auth"]["password"], "•••")
        self.assertEqual(definition["auth"]["password"], "secret")


class StoredSecretTests(unittest.TestCase):
    """The editor shows a stored secret as a mask. A masked or blank field must send the stored value, never the mask."""

    def stored(self, **auth):
        return {"auth": {"type": "basic", "username": "u", "password": "stored-pw", **auth}}

    def test_mask_is_replaced_by_the_stored_password(self):
        definition = rest_rules.normalize_definition({
            "verb": "GET", "path": "https://x.y/a",
            "auth": {"type": "basic", "username": "u", "password": rest_rules.SECRET_MASK},
        })
        rest_rules.keep_stored_secrets(definition, self.stored())
        self.assertEqual(definition["auth"]["password"], "stored-pw")
        request = rest_rules.build_request("", definition)
        self.assertEqual(request.headers["Authorization"], "Basic dTpzdG9yZWQtcHc=")  # u:stored-pw

    def test_blank_field_keeps_the_stored_value(self):
        definition = {"verb": "GET", "path": "https://x.y", "auth": {"type": "basic", "username": "u", "password": ""}}
        rest_rules.keep_stored_secrets(definition, self.stored())
        self.assertEqual(definition["auth"]["password"], "stored-pw")

    def test_a_retyped_secret_is_kept_as_typed(self):
        definition = {"verb": "GET", "path": "https://x.y", "auth": {"type": "basic", "username": "u", "password": "new"}}
        rest_rules.keep_stored_secrets(definition, self.stored())
        self.assertEqual(definition["auth"]["password"], "new")

    def test_stored_password_is_not_reused_for_another_auth_type(self):
        definition = {"verb": "GET", "path": "https://x.y", "auth": {"type": "bearer", "token": rest_rules.SECRET_MASK}}
        rest_rules.keep_stored_secrets(definition, self.stored())
        self.assertEqual(definition["auth"]["token"], rest_rules.SECRET_MASK)

    def test_no_stored_method_changes_nothing(self):
        definition = {"verb": "GET", "path": "https://x.y", "auth": {"type": "basic", "username": "u", "password": ""}}
        rest_rules.keep_stored_secrets(definition, None)
        self.assertEqual(definition["auth"]["password"], "")


class ApiKeyAuthorizationTests(unittest.TestCase):
    """A custom API-key header may carry the raw token in Authorization; the transport headers stay blocked."""

    def test_apikey_authorization_is_sent_as_is(self):
        request = rest_rules.build_request(
            "https://x.y",
            {"verb": "GET", "path": "a", "auth": {"type": "apikey", "header_name": "Authorization", "header_value": "eyJraw.token"}},
        )
        self.assertEqual(request.headers["Authorization"], "eyJraw.token")

    def test_apikey_authorization_name_is_accepted_when_saved(self):
        definition = rest_rules.normalize_definition(
            {"verb": "GET", "path": "x", "auth": {"type": "apikey", "header_name": "Authorization", "header_value": "t"}}
        )
        self.assertEqual(definition["auth"]["header_name"], "Authorization")

    def test_long_token_is_accepted(self):
        token = "e" * 3000
        definition = rest_rules.normalize_definition(
            {"verb": "GET", "path": "x", "auth": {"type": "bearer", "token": token}}
        )
        self.assertEqual(definition["auth"]["token"], token)

    def test_transport_header_is_still_rejected_for_apikey(self):
        with self.assertRaises(rest_rules.RestRuleError) as caught:
            rest_rules.normalize_definition(
                {"verb": "GET", "path": "x", "auth": {"type": "apikey", "header_name": "Host", "header_value": "v"}}
            )
        self.assertEqual(caught.exception.code, "rest_header_reserved")

    def test_typed_authorization_header_is_sent(self):
        definition = rest_rules.normalize_definition(
            {"verb": "GET", "path": "a", "headers": [{"name": "Authorization", "value": "4a2379d4"}]})
        request = rest_rules.build_request("https://x.y", definition)
        self.assertEqual(request.headers["Authorization"], "4a2379d4")

    def test_auth_tab_wins_over_a_typed_authorization_header(self):
        request = rest_rules.build_request("https://x.y", {
            "verb": "GET", "path": "a", "headers": [{"name": "Authorization", "value": "typed"}],
            "auth": {"type": "bearer", "token": "tok"}})
        self.assertEqual(request.headers["Authorization"], "Bearer tok")


if __name__ == "__main__":
    unittest.main()
