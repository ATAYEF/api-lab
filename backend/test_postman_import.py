"""Unit tests for the pure Postman collection import rules."""

import unittest

from backend import postman_import


COLLECTION = {
    "info": {
        "name": "User API",
        "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json",
    },
    "item": [
        {
            "name": "Users",
            "item": [
                {
                    "name": "List users",
                    "request": {
                        "method": "GET",
                        "url": {
                            "raw": "https://api.example.com/v1/users?page=2",
                            "host": ["api", "example", "com"],
                            "path": ["v1", "users"],
                            "query": [{"key": "page", "value": "2"}],
                        },
                        "header": [{"key": "Accept", "value": "application/json"}],
                        "auth": {"type": "bearer", "bearer": [{"key": "token", "value": "tkn"}]},
                    },
                },
                {
                    "name": "Create user",
                    "request": {
                        "method": "POST",
                        "url": "https://api.example.com/v1/users",
                        "body": {
                            "mode": "raw",
                            "raw": '{"name": "a"}',
                            "options": {"raw": {"language": "json"}},
                        },
                        "auth": {"type": "basic", "basic": [
                            {"key": "username", "value": "u"}, {"key": "password", "value": "p"},
                        ]},
                    },
                },
            ],
        },
        {
            "name": "Health",
            "request": {"method": "GET", "url": "https://status.example.com/ping"},
        },
    ],
}


class ParseCollectionTests(unittest.TestCase):
    def test_folders_and_requests_become_methods(self):
        imported = postman_import.parse_collection(COLLECTION)
        self.assertEqual(imported.title, "User API")
        self.assertEqual(len(imported.methods), 3)
        first = imported.methods[0]
        self.assertEqual(first.verb, "GET")
        self.assertEqual(first.path, "https://api.example.com/v1/users?page=2")
        self.assertEqual(first.base_url, "https://api.example.com")
        self.assertEqual(first.service_name, "Users")
        self.assertEqual(first.query_params, [{"name": "page", "value": "2"}])
        self.assertEqual(first.headers, [{"name": "Accept", "value": "application/json"}])
        self.assertEqual(first.auth, {"type": "bearer", "token": "tkn"})

    def test_json_body_and_basic_auth(self):
        imported = postman_import.parse_collection(COLLECTION)
        create = imported.methods[1]
        self.assertEqual(create.body, {"mode": "json", "text": '{"name": "a"}', "params": []})
        self.assertEqual(create.auth, {"type": "basic", "username": "u", "password": "p"})

    def test_root_level_requests_belong_to_the_collection(self):
        imported = postman_import.parse_collection(COLLECTION)
        health = imported.methods[2]
        self.assertEqual(health.service_name, "User API")
        self.assertEqual(health.base_url, "https://status.example.com")

    def test_urlencoded_body(self):
        document = {
            "info": {"name": "x", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [{"name": "f", "request": {
                "method": "POST", "url": "https://a.b/c",
                "body": {"mode": "urlencoded", "urlencoded": [{"key": "a", "value": "1"}]},
            }}],
        }
        imported = postman_import.parse_collection(document)
        self.assertEqual(imported.methods[0].body, {"mode": "form", "text": "", "params": [{"name": "a", "value": "1"}]})

    def test_request_without_url_is_skipped_with_a_warning(self):
        document = {
            "info": {"name": "x", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [{"name": "no-url", "request": {"method": "GET"}}],
        }
        with self.assertRaises(postman_import.PostmanError):
            postman_import.parse_collection(document)

    def test_not_a_collection_is_rejected(self):
        with self.assertRaises(postman_import.PostmanError) as caught:
            postman_import.parse_collection({"info": {"name": "x"}})
        self.assertEqual(caught.exception.code, "postman_invalid")


    def test_multipart_body_is_simplified_with_a_warning(self):
        document = {
            "info": {"name": "x", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [{"name": "upload", "request": {
                "method": "POST", "url": "https://a.b/up",
                "body": {"mode": "formdata", "formdata": [{"key": "file", "value": "x"}]},
            }}],
        }
        imported = postman_import.parse_collection(document)
        self.assertEqual(imported.methods[0].body["mode"], "form")
        self.assertTrue(any("multipart" in warning for warning in imported.warnings))

    def test_apikey_auth_maps_to_a_header(self):
        document = {
            "info": {"name": "x", "schema": "https://schema.getpostman.com/json/collection/v2.1.0/collection.json"},
            "item": [{"name": "k", "request": {
                "method": "GET", "url": "https://a.b/",
                "auth": {"type": "apikey", "apikey": [
                    {"key": "key", "value": "X-Key"}, {"key": "value", "value": "v"}, {"key": "in", "value": "header"},
                ]},
            }}],
        }
        imported = postman_import.parse_collection(document)
        self.assertEqual(imported.methods[0].auth, {"type": "apikey", "header_name": "X-Key", "header_value": "v"})


if __name__ == "__main__":
    unittest.main()
