import os
import unittest
from unittest.mock import patch

from web import mailer


class MailerTests(unittest.TestCase):
    def test_unconfigured_mailer_keeps_fallback_mode(self):
        with patch.dict(os.environ, {}, clear=True):
            self.assertFalse(mailer.configured())
            self.assertFalse(mailer.send_link(
                "invite", "user@example.com", "/register?invite=x", "24 saat"))

    def test_starttls_delivery_uses_absolute_public_link(self):
        env = {
            "KANITIZI_PUBLIC_BASE_URL": "https://audit.example.test",
            "KANITIZI_SMTP_HOST": "smtp.example.test",
            "KANITIZI_SMTP_PORT": "587",
            "KANITIZI_SMTP_SECURITY": "starttls",
            "KANITIZI_SMTP_USER": "mailer@example.test",
            "KANITIZI_SMTP_PASSWORD": "test-only",
            "KANITIZI_MAIL_FROM": "mailer@example.test",
        }
        with patch.dict(os.environ, env, clear=True), \
                patch("web.mailer.smtplib.SMTP") as smtp_cls:
            smtp = smtp_cls.return_value
            self.assertTrue(mailer.send_link(
                "reset", "user@example.test", "/reset/token", "30 dakika"))
            smtp.starttls.assert_called_once()
            smtp.login.assert_called_once_with("mailer@example.test", "test-only")
            message = smtp.send_message.call_args.args[0]
            self.assertEqual(message["To"], "user@example.test")
            self.assertIn("https://audit.example.test/reset/token",
                          message.get_content())


if __name__ == "__main__":
    unittest.main()
