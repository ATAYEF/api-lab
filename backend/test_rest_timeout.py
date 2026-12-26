import inspect
import unittest

from backend import settings, web_server


class RestTimeoutTests(unittest.TestCase):
    def test_missing_timeout_uses_the_configured_default(self):
        self.assertEqual(web_server._timeout_seconds({}), settings.REQUEST_TIMEOUT_SECONDS)

    def test_typed_timeout_is_used(self):
        self.assertEqual(web_server._timeout_seconds({"timeout": "45"}), 45.0)

    def test_timeout_is_limited_to_the_allowed_range(self):
        self.assertEqual(web_server._timeout_seconds({"timeout": 0}), 1.0)
        self.assertEqual(web_server._timeout_seconds({"timeout": 999}), 300.0)

    def test_invalid_timeout_is_refused(self):
        with self.assertRaises(web_server.ApiError):
            web_server._timeout_seconds({"timeout": "abc"})

    def test_runner_accepts_a_timeout_and_defaults_to_the_configured_one(self):
        parameter = inspect.signature(web_server._run_rest_request).parameters["timeout"]
        self.assertIsNone(parameter.default)


if __name__ == "__main__":
    unittest.main()
