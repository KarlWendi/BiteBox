import os
import unittest
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.security import HTTPBasicCredentials
from starlette.requests import Request

from staff_auth import require_staff


class StaffAuthDependencyTests(unittest.TestCase):
    def make_request(self, authorization=""):
        headers = [(b"authorization", authorization.encode())] if authorization else []
        return Request({"type": "http", "headers": headers})

    def test_configured_basic_credentials_are_accepted(self):
        credentials = HTTPBasicCredentials.model_validate({
            "username": "staff",
            "password": "long-enough-password",
        })
        with patch.dict(os.environ, {
            "TAKEAWAY_STAFF_USERNAME": "staff",
            "TAKEAWAY_STAFF_PASSWORD": "long-enough-password",
        }):
            self.assertIsNone(require_staff(self.make_request(), credentials))

    def test_unconfigured_staff_login_fails_closed(self):
        with patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(HTTPException) as raised:
                require_staff(self.make_request())

        self.assertEqual(raised.exception.status_code, 403)

    def test_invalid_basic_credentials_return_authentication_challenge(self):
        credentials = HTTPBasicCredentials.model_validate({
            "username": "staff",
            "password": "wrong-password",
        })
        with patch.dict(os.environ, {
            "TAKEAWAY_STAFF_USERNAME": "staff",
            "TAKEAWAY_STAFF_PASSWORD": "long-enough-password",
        }):
            with self.assertRaises(HTTPException) as raised:
                require_staff(self.make_request(), credentials)

        self.assertEqual(raised.exception.status_code, 401)
        self.assertEqual(raised.exception.headers["WWW-Authenticate"], "Basic")

    def test_staff_bearer_token_uses_account_dependency(self):
        request = self.make_request("Bearer " + "unit-test")
        staff_user = {"id": 2, "role": "staff"}
        with patch("accounts.session_user", return_value=staff_user) as session_user:
            result = require_staff(request)

        self.assertIs(result, staff_user)
        session_user.assert_called_once_with(request)

    def test_customer_bearer_token_is_forbidden(self):
        request = self.make_request("Bearer " + "unit-test")
        with patch("accounts.session_user", return_value={"id": 3, "role": "customer"}):
            with self.assertRaises(HTTPException) as raised:
                require_staff(request)

        self.assertEqual(raised.exception.status_code, 403)


if __name__ == "__main__":
    unittest.main()
