"""Unit tests for the pure OpenAPI import rules."""

import json
import unittest

from backend import openapi_rules


DOCUMENT = {
    "openapi": "3.0.3",
    "info": {"title": "UserService", "version": "1.0"},
    "servers": [{"url": "https://api.example.com/v1", "description": "production"}],
    "components": {"securitySchemes": {"bearerAuth": {"type": "http", "scheme": "bearer"}}},
    "paths": {
        "/users": {
            "get": {
                "summary": "List users",
                "parameters": [
                    {"name": "page", "in": "query", "schema": {"type": "integer"}, "example": 1},
                    {"name": "X-Trace", "in": "header", "schema": {"type": "string"}},
                ],
                "responses": {"200": {"description": "ok"}},
            },
            "post": {
                "summary": "Create a user",
                "requestBody": {"content": {"application/json": {"schema": {
                    "type": "object",
                    "properties": {"name": {"type": "string"}, "age": {"type": "integer"}},
                }}}},
                "responses": {"201": {"description": "created"}},
            },
        },
        "/users/{id}": {
            "get": {
                "operationId": "getUser",
                "parameters": [{"name": "id", "in": "path", "schema": {"type": "string"}}],
                "responses": {"200": {"description": "ok"}},
            },
        },
    },
}


class ParseOpenApiTests(unittest.TestCase):
    def test_full_document_becomes_methods(self):
        imported = openapi_rules.parse_openapi(DOCUMENT)
        self.assertEqual(imported.title, "UserService")
        self.assertEqual(len(imported.methods), 3)
        first = imported.methods[0]
        self.assertEqual(first.verb, "GET")
        self.assertEqual(first.path, "/users")
        self.assertEqual(first.base_url, "https://api.example.com/v1")
        self.assertEqual(first.title, "List users")
        self.assertEqual(first.query_params, [{"name": "page", "value": "1"}])
        self.assertEqual(first.headers, [{"name": "X-Trace", "value": ""}])
        self.assertEqual(first.auth, {"type": "bearer", "token": ""})

    def test_body_sample_is_generated(self):
        imported = openapi_rules.parse_openapi(DOCUMENT)
        post = next(method for method in imported.methods if method.verb == "POST")
        self.assertEqual(post.body["mode"], "json")
        self.assertEqual(json.loads(post.body["text"]), {"name": "", "age": 0})

    def test_operation_names_are_stable_and_braces_are_dropped(self):
        imported = openapi_rules.parse_openapi(DOCUMENT)
        names = [method.operation for method in imported.methods]
        self.assertIn("GET_users", names)
        self.assertIn("POST_users", names)
        self.assertIn("GET_users_id", names)

    def test_path_parameters_are_not_query_parameters(self):
        imported = openapi_rules.parse_openapi(DOCUMENT)
        get_by_id = next(method for method in imported.methods if method.path == "/users/{id}")
        self.assertEqual(get_by_id.query_params, [])

    def test_shared_parameters_apply_to_every_verb(self):
        document = json.loads(json.dumps(DOCUMENT))
        document["paths"]["/users"]["parameters"] = [{"name": "lang", "in": "query", "schema": {"type": "string"}}]
        imported = openapi_rules.parse_openapi(document)
        for method in imported.methods:
            if method.path == "/users":
                self.assertIn({"name": "lang", "value": ""}, method.query_params)

    def test_yaml_is_refused_with_a_clear_code(self):
        with self.assertRaises(openapi_rules.OpenApiError) as caught:
            openapi_rules.parse_openapi_text("openapi: 3.0.3\npaths: {}\n")
        self.assertEqual(caught.exception.code, "openapi_yaml_not_supported")

    def test_broken_json_is_invalid(self):
        with self.assertRaises(openapi_rules.OpenApiError) as caught:
            openapi_rules.parse_openapi_text("{not json")
        self.assertEqual(caught.exception.code, "openapi_invalid")

    def test_document_without_paths_is_invalid(self):
        with self.assertRaises(openapi_rules.OpenApiError):
            openapi_rules.parse_openapi({"openapi": "3.0.3", "paths": {}})

    def test_swagger_2_host_and_base_path_become_the_base_url(self):
        document = {
            "swagger": "2.0", "info": {"title": "Old"},
            "host": "old.example.com", "basePath": "/api", "schemes": ["https"],
            "paths": {"/ping": {"get": {"responses": {"200": {"description": "ok"}}}}},
        }
        imported = openapi_rules.parse_openapi(document)
        self.assertEqual(imported.methods[0].base_url, "https://old.example.com/api")

    def test_missing_servers_gives_a_warning_and_no_base_url(self):
        document = json.loads(json.dumps(DOCUMENT))
        del document["servers"]
        imported = openapi_rules.parse_openapi(document)
        self.assertEqual(imported.methods[0].base_url, "")
        self.assertTrue(any("servers" in warning for warning in imported.warnings))

    def test_basic_and_apikey_security_schemes_map_to_internal_auth(self):
        for scheme, expected in (
            ({"type": "http", "scheme": "basic"}, {"type": "basic", "username": "", "password": ""}),
            ({"type": "apiKey", "name": "X-Key", "in": "header"},
             {"type": "apikey", "header_name": "X-Key", "header_value": ""}),
        ):
            document = json.loads(json.dumps(DOCUMENT))
            document["components"]["securitySchemes"] = {"s": scheme}
            imported = openapi_rules.parse_openapi(document)
            self.assertEqual(imported.methods[0].auth, expected)



if __name__ == "__main__":
    unittest.main()
