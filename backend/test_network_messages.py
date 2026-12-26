import unittest

from backend import network_messages


class ExplainTests(unittest.TestCase):
    def test_unknown_host_is_explained_in_persian(self):
        text = network_messages.explain("[Errno -2] Name or service not known")
        self.assertIn("نشانی سرویس پیدا نشد", text)
        self.assertNotIn("Errno", text)

    def test_timeout_and_refusal_have_their_own_sentence(self):
        self.assertIn("مهلت", network_messages.explain("timed out"))
        self.assertIn("رد کرد", network_messages.explain("[Errno 111] Connection refused"))

    def test_certificate_and_dropped_connection(self):
        self.assertIn("گواهی", network_messages.explain("SSL: CERTIFICATE_VERIFY_FAILED"))
        self.assertIn("ناگهان بست", network_messages.explain("Remote end closed connection without response"))

    def test_unknown_error_gets_the_general_sentence(self):
        self.assertEqual(network_messages.explain("something odd"), network_messages.DEFAULT)

    def test_every_sentence_is_persian(self):
        for _patterns, sentence in network_messages._RULES:
            self.assertTrue(any("\u0600" <= ch <= "\u06FF" for ch in sentence), sentence)


if __name__ == "__main__":
    unittest.main()
