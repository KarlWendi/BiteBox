import os
import tempfile
import unittest
from unittest.mock import Mock, patch

import httpx

import web_client
from test_support import STAFF_AUTH, configure_staff


class WebClientRetryTests(unittest.TestCase):
    def tearDown(self):
        web_client._close_embedded_client()

    @patch("web_client.time.sleep")
    @patch("web_client.httpx.request")
    def test_get_retries_while_service_wakes(self, request, sleep):
        waking = Mock(status_code=503, is_error=True)
        ready = Mock(status_code=200, is_error=False)
        ready.json.return_value = {"status": "ready"}
        request.side_effect = [waking, ready]

        result = web_client.request_api("GET", "/")

        self.assertEqual(result, {"status": "ready"})
        self.assertEqual(request.call_count, 2)
        sleep.assert_called_once_with(web_client.READ_RETRY_SECONDS)

    @patch("web_client.time.sleep")
    @patch("web_client.httpx.request")
    def test_post_is_never_retried(self, request, sleep):
        request.side_effect = httpx.ConnectError("connection lost")

        with self.assertRaises(web_client.APIError):
            web_client.request_api("POST", "/checkout", json={"items": []})

        request.assert_called_once()
        sleep.assert_not_called()

    @patch("web_client.httpx.request")
    def test_public_demo_uses_embedded_api(self, remote_request):
        configure_staff(self)
        from api import create_app
        from database import initialise_database

        with tempfile.TemporaryDirectory() as temporary_directory:
            database_path = os.path.join(temporary_directory, "demo.db")
            with (
                patch.dict(os.environ, {"TAKEAWAY_TEMPORARY_DEMO": "1"}),
                patch(
                    "web_client._create_embedded_app",
                    return_value=create_app(database_path),
                ),
                patch(
                    "web_client._initialise_embedded_database",
                    side_effect=lambda: initialise_database(database_path),
                ),
            ):
                result = web_client.request_api("GET", "/menu")
                self.assertEqual(web_client.request_api("GET", "/orders", auth=STAFF_AUTH), [])
                with self.assertRaises(web_client.APIError):
                    web_client.request_api("GET", "/orders")
                web_client._close_embedded_client()

        self.assertGreater(len(result), 3)
        self.assertEqual(result[0]["name"], "Cheeseburger")
        remote_request.assert_not_called()

    @patch("web_client.httpx.request")
    def test_request_api_reads_api_url_dynamically(self, request):
        ready = Mock(status_code=200, is_error=False)
        ready.json.return_value = {"status": "ok"}
        request.return_value = ready

        with patch.dict(os.environ, {"TAKEAWAY_API_URL": "https://api.example.com/"}):
            result = web_client.request_api("GET", "/health")

        self.assertEqual(result, {"status": "ok"})
        request.assert_called_once_with("GET", "https://api.example.com/health", timeout=10)

    def test_load_streamlit_secrets_respects_existing_env_and_allowlist(self):
        class BrokenSecrets:
            def get(self, key):
                if key == "SMTP_PASS":
                    raise RuntimeError("secrets unavailable")
                return {
                    "TAKEAWAY_API_URL": "https://api.example.com",
                    "TAKEAWAY_TEMPORARY_DEMO": "1",
                    "SMTP_HOST": "   ",
                    "UNRELATED_KEY": "should-not-copy",
                }.get(key)

        environ = {"TAKEAWAY_TEMPORARY_DEMO": "0"}
        loaded = web_client.load_streamlit_secrets(BrokenSecrets(), environ=environ)

        self.assertEqual(loaded, ["TAKEAWAY_API_URL"])
        self.assertEqual(environ["TAKEAWAY_API_URL"], "https://api.example.com")
        self.assertEqual(environ["TAKEAWAY_TEMPORARY_DEMO"], "0")
        self.assertNotIn("SMTP_HOST", environ)
        self.assertNotIn("SMTP_PASS", environ)
        self.assertNotIn("UNRELATED_KEY", environ)


if __name__ == "__main__":
    unittest.main()
