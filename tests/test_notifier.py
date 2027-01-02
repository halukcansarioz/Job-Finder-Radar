import unittest
from unittest.mock import patch

from src.notifier import build_html_report, send_email_digest


class TestEmailNotifications(unittest.TestCase):
    def setUp(self):
        self.env = {
            "smtp_host": "smtp.example.com",
            "smtp_port": 587,
            "smtp_user": "sender@example.com",
            "smtp_password": "test-app-password",
            "email_to": "recipient@example.com",
            "email_from_name": "Job Finder Radar",
        }

    def test_missing_smtp_settings_skip_without_connecting(self):
        for key in ("smtp_user", "smtp_password", "email_to"):
            with self.subTest(missing=key):
                env = dict(self.env)
                env[key] = ""
                with patch("src.notifier.smtplib.SMTP") as smtp:
                    ok, message = send_email_digest("Test", "<p>Test</p>", env)

                self.assertFalse(ok)
                self.assertIn("tanımlı değil", message)
                smtp.assert_not_called()

    def test_successful_send_uses_starttls_and_configured_recipient(self):
        with patch("src.notifier.smtplib.SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value

            ok, message = send_email_digest("Test subject", "<p>Test</p>", self.env)

        self.assertTrue(ok)
        self.assertIn("E-posta gönderildi", message)
        smtp.assert_called_once_with("smtp.example.com", 587, timeout=20)
        server.starttls.assert_called_once_with()
        server.login.assert_called_once_with("sender@example.com", "test-app-password")
        args = server.sendmail.call_args.args
        self.assertEqual(args[0], "sender@example.com")
        self.assertEqual(args[1], ["recipient@example.com"])
        self.assertIn("Test subject", args[2])

    def test_smtp_connection_errors_return_a_failure(self):
        with patch("src.notifier.smtplib.SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value
            server.starttls.side_effect = OSError("connection unavailable")

            ok, message = send_email_digest("Test", "<p>Test</p>", self.env)

        self.assertFalse(ok)
        self.assertIn("E-posta gönderilemedi", message)
        self.assertNotIn("connection unavailable", message)
        server.login.assert_not_called()

    def test_smtp_authentication_errors_do_not_expose_server_details(self):
        with patch("src.notifier.smtplib.SMTP") as smtp:
            server = smtp.return_value.__enter__.return_value
            server.login.side_effect = RuntimeError("server echoed test-app-password")

            ok, message = send_email_digest("Test", "<p>Test</p>", self.env)

        self.assertFalse(ok)
        self.assertIn("E-posta gönderilemedi", message)
        self.assertNotIn("test-app-password", message)
        self.assertNotIn("server echoed", message)

    def test_email_report_escapes_listing_text_and_rejects_unsafe_links(self):
        report = build_html_report(
            [
                {
                    "listing_type": "job",
                    "title": "<script>alert(1)</script>",
                    "company": "<img src=x onerror=alert(1)>",
                    "location": "Kocaeli",
                    "source": "Example",
                    "score": 50,
                    "url": "javascript:alert(1)",
                    "category": "genel",
                }
            ]
        )

        self.assertNotIn("<script>alert(1)</script>", report)
        self.assertNotIn("<img src=x onerror=alert(1)>", report)
        self.assertIn("&lt;script&gt;alert(1)&lt;/script&gt;", report)
        self.assertIn("&lt;img src=x onerror=alert(1)&gt;", report)
        self.assertIn('href="#"', report)

    def test_email_report_rejects_credentials_and_malformed_http_urls(self):
        unsafe_urls = (
            "https://user:secret@example.com/jobs/1",
            "https://@example.com/jobs/1",
            "https:///jobs/1",
            "https://example.com:invalid/jobs/1",
            "https://example.com:99999/jobs/1",
            "https://bad host.example/jobs/1",
            "mailto:jobs@example.com",
        )
        for url in unsafe_urls:
            with self.subTest(url=url):
                report = build_html_report(
                    [{
                        "listing_type": "job",
                        "title": "Backend Engineer",
                        "company": "Example",
                        "location": "Remote",
                        "source": "Example",
                        "score": 50,
                        "url": url,
                    }]
                )
                self.assertIn('href="#"', report)
                self.assertNotIn("secret", report)


if __name__ == "__main__":
    unittest.main()
