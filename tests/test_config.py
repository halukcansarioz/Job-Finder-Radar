"""SMTP configuration defaults and overrides."""
import os
import unittest
from unittest.mock import patch

from src.config import get_env_settings


class TestSmtpConfiguration(unittest.TestCase):
    def test_empty_smtp_host_and_port_fall_back_to_gmail_defaults(self):
        with patch.dict(os.environ, {"SMTP_HOST": "", "SMTP_PORT": ""}, clear=False):
            settings = get_env_settings()

        self.assertEqual(settings["smtp_host"], "smtp.gmail.com")
        self.assertEqual(settings["smtp_port"], 587)

    def test_custom_smtp_host_and_port_are_preserved(self):
        with patch.dict(
            os.environ,
            {"SMTP_HOST": "smtp.example.net", "SMTP_PORT": "2525"},
            clear=False,
        ):
            settings = get_env_settings()

        self.assertEqual(settings["smtp_host"], "smtp.example.net")
        self.assertEqual(settings["smtp_port"], 2525)


if __name__ == "__main__":
    unittest.main()
