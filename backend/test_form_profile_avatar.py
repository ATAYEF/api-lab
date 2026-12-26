import unittest

from backend import form_profile_rules as rules
from backend import messages


class AvatarRuleTests(unittest.TestCase):
    def test_no_choice_gives_the_default_picture(self):
        self.assertEqual(rules.clean_avatar(None), rules.DEFAULT_AVATAR)
        self.assertEqual(rules.clean_avatar(""), rules.DEFAULT_AVATAR)

    def test_every_offered_picture_is_accepted(self):
        for avatar in rules.AVATARS:
            self.assertEqual(rules.clean_avatar(avatar), avatar)

    def test_an_unknown_picture_is_refused(self):
        for bad in ("<script>", "../etc", "ROCKET", 5):
            with self.assertRaises(rules.FormProfileError, msg=repr(bad)) as ctx:
                rules.clean_avatar(bad)
            self.assertEqual(ctx.exception.code, "form_profile_avatar_invalid")

    def test_the_refusal_has_a_message(self):
        self.assertNotEqual(messages.text("form_profile_avatar_invalid"), "form_profile_avatar_invalid")

    def test_the_list_has_no_repeats_and_starts_with_the_default(self):
        self.assertEqual(len(set(rules.AVATARS)), len(rules.AVATARS))
        self.assertEqual(rules.AVATARS[0], rules.DEFAULT_AVATAR)

    def test_the_pictures_in_the_page_are_the_ones_the_server_accepts(self):
        import re
        from pathlib import Path
        script = (Path(__file__).resolve().parent.parent / "ui" / "app.js").read_text(encoding="utf-8")
        in_page = tuple(re.findall(r'\{ id: "(\w+)", label:', script))
        self.assertEqual(in_page, rules.AVATARS)


if __name__ == "__main__":
    unittest.main()
