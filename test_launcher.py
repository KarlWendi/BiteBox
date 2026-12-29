"""Tests for the cross-platform start_website.py launcher helpers."""
import importlib.util
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import start_website


class LauncherTests(unittest.TestCase):
    def test_load_dotenv_parses_values_without_overwriting_existing_env(self):
        with tempfile.TemporaryDirectory() as folder:
            env_path = Path(folder) / ".env"
            env_path.write_text(
                "\n".join([
                    "# Comment line",
                    "TAKEAWAY_API_URL=http://127.0.0.1:9000",
                    "export TAKEAWAY_WEBSITE_URL='https://bitebox.example'",
                    'SMTP_USER="mailer@example.com"',
                    "EXISTING_KEY=from_file",
                    "MALFORMED_LINE",
                ]),
                encoding="utf-8",
            )
            environ = {"EXISTING_KEY": "already_set"}
            loaded = start_website.load_dotenv(env_path, environ=environ)

        self.assertEqual(
            loaded,
            ["TAKEAWAY_API_URL", "TAKEAWAY_WEBSITE_URL", "SMTP_USER"],
        )
        self.assertEqual(environ["TAKEAWAY_API_URL"], "http://127.0.0.1:9000")
        self.assertEqual(environ["TAKEAWAY_WEBSITE_URL"], "https://bitebox.example")
        self.assertEqual(environ["SMTP_USER"], "mailer@example.com")
        self.assertEqual(environ["EXISTING_KEY"], "already_set")

    def test_find_project_python_checks_posix_and_windows_venv(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNone(start_website.find_project_python(root))

            posix_py = root / ".venv" / "bin" / "python"
            posix_py.parent.mkdir(parents=True)
            posix_py.write_text("", encoding="utf-8")
            self.assertEqual(start_website.find_project_python(root), posix_py)

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            win_py = root / ".venv" / "Scripts" / "python.exe"
            win_py.parent.mkdir(parents=True)
            win_py.write_text("", encoding="utf-8")
            self.assertEqual(start_website.find_project_python(root), win_py)

    def test_missing_packages_raise_helpful_error_without_venv(self):
        with tempfile.TemporaryDirectory() as folder:
            with patch.object(importlib.util, "find_spec", return_value=None):
                with self.assertRaisesRegex(RuntimeError, r"requirements\.txt"):
                    start_website.relaunch_with_project_python_if_needed(Path(folder))


if __name__ == "__main__":
    unittest.main()
