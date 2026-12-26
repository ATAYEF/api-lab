import json
import tempfile
import unittest
from pathlib import Path

from backend import messages, user_profile, web_server


class UserProfileTests(unittest.TestCase):
    def setUp(self):
        self._dir = tempfile.TemporaryDirectory()
        self.root = Path(self._dir.name) / "data"

    def tearDown(self):
        self._dir.cleanup()

    def test_nothing_saved_gives_empty_values(self):
        card = user_profile.load(self.root)
        self.assertEqual(card["username"], "")
        self.assertEqual(card["install_id"], "")

    def test_a_valid_card_is_saved_with_an_install_id(self):
        card = user_profile.save(self.root, {"username": "ata.a", "display_name": "عطا", "email": "ata@example.com"})
        self.assertEqual(len(card["install_id"]), 32)
        self.assertEqual(user_profile.load(self.root)["display_name"], "عطا")
        self.assertEqual(json.loads((self.root / user_profile.FILE_NAME).read_text(encoding="utf-8"))["email"], "ata@example.com")

    def test_the_install_id_stays_the_same_after_edits(self):
        first = user_profile.save(self.root, {"username": "ata"})["install_id"]
        second = user_profile.save(self.root, {"username": "ata2", "email": ""})["install_id"]
        self.assertEqual(first, second)

    def test_username_is_required_and_limited(self):
        with self.assertRaises(user_profile.ProfileError) as ctx:
            user_profile.save(self.root, {"username": "  "})
        self.assertEqual((ctx.exception.code, ctx.exception.field), ("user_profile_username_required", "username"))
        for bad in ("ab", "a" * 33, "نام", "ali sam", "ali@x"):
            with self.assertRaises(user_profile.ProfileError, msg=bad) as ctx:
                user_profile.save(self.root, {"username": bad})
            self.assertEqual(ctx.exception.code, "user_profile_username_invalid")

    def test_display_name_length_is_limited(self):
        with self.assertRaises(user_profile.ProfileError) as ctx:
            user_profile.save(self.root, {"username": "ata", "display_name": "ن" * 61})
        self.assertEqual(ctx.exception.field, "display_name")
        user_profile.save(self.root, {"username": "ata", "display_name": "ن" * 60})

    def test_email_is_optional_but_checked_when_given(self):
        user_profile.save(self.root, {"username": "ata", "email": ""})
        for bad in ("ata", "ata@", "ata@example", "a b@example.com"):
            with self.assertRaises(user_profile.ProfileError, msg=bad) as ctx:
                user_profile.save(self.root, {"username": "ata", "email": bad})
            self.assertEqual((ctx.exception.code, ctx.exception.field), ("user_profile_email_invalid", "email"))

    def test_an_unreadable_file_gives_empty_values(self):
        self.root.mkdir(parents=True)
        (self.root / user_profile.FILE_NAME).write_text("[not an object", encoding="utf-8")
        self.assertEqual(user_profile.load(self.root)["username"], "")


    def test_every_profile_error_has_a_message(self):
        for code in ("user_profile_username_required", "user_profile_username_invalid",
                     "user_profile_display_name_too_long", "user_profile_email_invalid", "user_profile_save_failed"):
            self.assertNotEqual(messages.text(code), code, code)

    def test_the_endpoints_are_registered(self):
        routes = {key for key in web_server._Handler.__dict__ if key.startswith("_user_profile")}
        self.assertEqual(routes, {"_user_profile_get", "_user_profile_save"})


if __name__ == "__main__":
    unittest.main()
