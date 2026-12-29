"""Exercise account controls through the rendered website and real API routes."""
import os
import re
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient
from streamlit.testing.v1 import AppTest

from api import create_app
from web_client import APIError

from contextlib import closing
from database import connect

PASSWORD = 'Pass123!word_12345'
ADMIN_PASSCODE = 'AdminPass123!'


class AccountWebsiteTests(unittest.TestCase):
    def latest_verification_code(self, email):
        for recipient, subject, body in reversed(self.sent_emails):
            if recipient == email and 'Verification' in subject:
                match = re.search(r'\b(\d{6})\b', body)
                if match:
                    return match.group(1)
        self.fail(f'No verification code sent to {email}')

    def test_admin_invitation_registration_and_login(self):
        self.login('owner')
        self.click('Create admin invitation')
        invitation = self.app.session_state['created_invitation']
        self.assertTrue(any('admin_invite=' in code.value for code in self.app.code))
        self.click('Sign out')
        self.app.query_params['admin_invite'] = invitation['token']
        self.app.run()
        self.assertNotIn('admin_invite', self.app.query_params)
        self.fill('First name', 'New')
        self.fill('Surname', 'Admin')
        self.fill('Email address', 'newadmin@example.com')
        self.fill('Phone number', '+1234567890')
        self.fill('Admin username', 'invitedadmin')
        self.fill('Admin passcode', ADMIN_PASSCODE)
        self.fill('Admin password', PASSWORD)
        self.fill('Confirm admin password', PASSWORD)
        self.click('Create administrator account')
        code = self.latest_verification_code('newadmin@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')
        self.assertTrue(any('verified' in notice.value.lower() for notice in self.app.success))
        self.login('invitedadmin')
        self.assertTrue(any(b.label == 'Create admin invitation' for b in self.app.button))

    def test_signed_in_invitation_keeps_link_after_logout(self):
        self.login('owner')
        self.click('Create admin invitation')
        token = self.app.session_state['created_invitation']['token']
        self.app.query_params['admin_invite'] = token
        self.app.run()
        self.click('Sign out and continue with invitation')
        self.assertEqual(self.app.session_state['admin_invite_token'], token)
        self.fill('First name', 'Second')
        self.fill('Surname', 'Admin')
        self.fill('Email address', 'secondadmin@example.com')
        self.fill('Phone number', '+1234567890')
        self.fill('Admin username', 'secondadmin')
        self.fill('Admin passcode', ADMIN_PASSCODE)
        self.fill('Admin password', PASSWORD)
        self.fill('Confirm admin password', PASSWORD)
        self.click('Create administrator account')
        code = self.latest_verification_code('secondadmin@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')
        self.login('secondadmin')
        self.assertTrue(any(b.label == 'Create admin invitation' for b in self.app.button))

    def test_registration_errors_preserve_details_for_correction(self):
        self.open_registration()
        self.fill('First name', 'Test')
        self.fill('Surname', 'User')
        self.fill('Email address', 'bademail')
        self.fill('Phone number', '+1234567890')
        self.fill('Choose a username', 'bad name')
        self.fill('Choose a password', PASSWORD)
        self.fill('Confirm password', PASSWORD)
        self.click('Create account')
        self.assertIn('username', self.app.error[0].value.lower())
        self.assertEqual(next(f.value for f in self.app.text_input if f.label == 'Choose a username'), 'bad name')
        self.fill('Choose a username', 'validuser')
        self.click('Create account')
        self.assertIn('email', self.app.error[0].value.lower())
        self.fill('Email address', 'valid@example.com')
        self.click('Create account')
        code = self.latest_verification_code('valid@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')
        self.login('validuser')
        self.assertTrue(any(b.label == 'Sign out' for b in self.app.button))

    def test_invitation_error_can_be_corrected_and_used_link_disappears(self):
        self.login('owner')
        self.click('Create admin invitation')
        token = self.app.session_state['created_invitation']['token']
        self.app.query_params['admin_invite'] = token
        self.app.run()
        self.click('Sign out and continue with invitation')
        self.fill('First name', 'Owner')
        self.fill('Surname', 'Admin')
        self.fill('Email address', 'owner@example.com')
        self.fill('Phone number', '+1234567890')
        self.fill('Admin username', 'owner')
        self.fill('Admin passcode', ADMIN_PASSCODE)
        self.fill('Admin password', PASSWORD)
        self.fill('Confirm admin password', PASSWORD)
        self.click('Create administrator account')
        self.assertIn('unavailable', self.app.error[0].value)
        self.fill('Admin username', 'correctedadmin')
        self.fill('Email address', 'correctedadmin@example.com')
        self.click('Create administrator account')
        code = self.latest_verification_code('correctedadmin@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')
        self.login('correctedadmin')
        self.click('Create admin invitation')
        invitation = self.app.session_state['created_invitation']
        self.client.post('/auth/accept-invitation', json={
            'token': invitation['token'], 'username': 'anotheradmin', 'password': PASSWORD,
            'name': 'A', 'surname': 'B', 'email': 'another@example.com',
            'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE})
        self.app.run()
        self.assertFalse(any('admin_invite=' in code.value for code in self.app.code))

    def setUp(self):
        self.sent_emails = []
        self.enterContext(patch('accounts.send_email', side_effect=lambda *args: self.sent_emails.append(args)))
        self.enterContext(patch.dict(os.environ, {
            'TAKEAWAY_ADMIN_USERNAME': 'owner',
            'TAKEAWAY_ADMIN_PASSWORD': PASSWORD,
            'TAKEAWAY_ADMIN_PASSCODE': ADMIN_PASSCODE,
        }))
        folder = self.enterContext(TemporaryDirectory())
        self.client = self.enterContext(TestClient(create_app(Path(folder) / 'test.db')))

        def request(method, path, **kwargs):
            response = self.client.request(method, path, **kwargs)
            if response.is_error:
                raise APIError(response.json()['detail'])
            return response.json()

        self.enterContext(patch('web_client.request_api', side_effect=request))
        self.app = AppTest.from_file(str(Path(__file__).with_name('website.py')), default_timeout=20).run()

    def fill(self, label, value):
        next(field for field in self.app.text_input if field.label == label).set_value(value)

    def click(self, label):
        next(button for button in self.app.button if button.label == label).click().run()
        self.assertFalse(self.app.exception)

    def open_account(self):
        if not ('account_page' in self.app.session_state and self.app.session_state['account_page']):
            self.app.button(key='open_account').click().run()

    def select_sign_in_tab(self, option, role):
        if self.app.session_state.get('sign_in_role') != role or self.app.session_state.get('sign_in_role_selector') != option:
            self.app.session_state['sign_in_role_selector'] = option
            self.app.session_state['sign_in_role'] = role
            self.app.run()

    def login(self, username, password=PASSWORD):
        self.open_account()
        if username in {'owner', 'invitedadmin', 'secondadmin', 'correctedadmin'}:
            self.select_sign_in_tab('Administrator Sign In', 'admin')
            self.fill('Admin username or email', username)
            self.fill('Admin password', password)
            self.click('Sign in as Administrator')
        elif username == 'helper':
            self.select_sign_in_tab('Staff Sign In', 'staff')
            self.fill('Staff username or email', username)
            self.fill('Staff password', password)
            self.click('Sign in as Staff')
        else:
            self.select_sign_in_tab('Customer Sign In', 'customer')
            self.fill('Account username or email', username)
            self.fill('Account password', password)
            self.click('Sign in')

    def open_registration(self):
        self.open_account()
        if self.app.session_state['account_page'] != 'register':
            self.select_sign_in_tab('Customer Sign In', 'customer')
            self.click("Don't have an account? Create a customer account")

    def register(self, username):
        self.open_registration()
        self.fill('Choose a username', username)
        self.fill('Email address', f'{username}@example.com')
        self.fill('First name', 'Test')
        self.fill('Surname', 'User')
        self.fill('Phone number', '+1234567890')
        self.fill('Choose a password', PASSWORD)
        self.fill('Confirm password', PASSWORD)
        self.click('Create account')
        code = self.latest_verification_code(f'{username}@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')

    def test_customer_registration_checkout_history_and_logout(self):
        self.register('alice')
        self.login('alice')
        self.assertFalse(any(button.label == 'Create staff account' for button in self.app.button))
        self.click('🍔 BiteBox')
        self.click('Add to trolley')
        self.click('Checkout')
        self.assertEqual(self.app.dataframe[0].value['Order'].tolist(), ['#1'])
        self.assertFalse(any('enter your private tracking code' in info.value for info in self.app.info))
        self.open_account()
        self.click('Sign out')
        self.assertEqual(len(self.app.dataframe), 0)
        self.register('bob')
        self.login('bob')
        self.assertEqual(len(self.app.dataframe), 0)
        self.open_account()
        self.click('Sign out')
        self.login('alice')
        self.click('🍔 BiteBox')
        self.assertEqual(self.app.dataframe[0].value['Order'].tolist(), ['#1'])

    def test_admin_stock_staff_creation_and_access_control(self):
        self.login('owner')
        stock = next(field for field in self.app.number_input if field.label == 'New available stock')
        self.assertEqual(stock.value, 20)
        next(field for field in self.app.selectbox if field.label == 'Product to update').select(2).run()
        stock = next(field for field in self.app.number_input if field.label == 'New available stock')
        self.assertEqual(stock.value, 30)
        stock.set_value(45)
        self.click('Update stock')
        self.assertEqual(self.client.get('/menu').json()[1]['stock'], 45)
        self.fill('First name', 'Help')
        self.fill('Surname', 'Er')
        self.fill('Email address', 'helper@example.com')
        self.fill('Phone number', '+1234567890')
        self.fill('New staff username', 'helper')
        self.fill('Temporary staff password', PASSWORD)
        self.fill('Confirm staff password', PASSWORD)
        self.click('Create staff account')
        vcode = self.latest_verification_code('helper@example.com')
        self.client.post('/auth/verify-email', json={'username_or_email': 'helper', 'code': vcode})
        self.click('Disable helper')
        self.assertEqual(self.client.post('/auth/login', json={'username': 'helper', 'password': PASSWORD}).status_code, 401)
        self.click('Enable helper')
        self.client.post('/orders', json={'item_id': 1, 'quantity': 1})
        self.open_account()
        self.click('Sign out')
        self.login('helper')
        self.assertIn('account_session', self.app.session_state)
        self.assertEqual(self.app.session_state['account_session']['user']['role'], 'staff')
        self.assertFalse(any(button.label == 'Create staff account' for button in self.app.button))
        self.click('🍔 BiteBox')
        self.click('Kitchen controls')
        self.click('Order #1: mark as preparing')

    def test_registration_has_its_own_page(self):
        self.open_account()
        self.assertFalse(any(f.label == 'Choose a username' for f in self.app.text_input))
        self.open_registration()
        self.assertTrue(any(f.label == 'Choose a username' for f in self.app.text_input))
        self.assertFalse(any(f.label == 'Account username or email' for f in self.app.text_input))
        self.click('Already have an account? Sign in')
        self.assertTrue(any(f.label == 'Account username or email' for f in self.app.text_input))
        self.assertFalse(any(f.label == 'Choose a username' for f in self.app.text_input))

    def test_account_navigation_preserves_trolley(self):
        self.click('Add to trolley')
        self.assertEqual(self.app.session_state['trolley'], {1: 1})
        self.register('alice')
        self.assertFalse(any(b.label == 'Checkout' for b in self.app.button))
        self.login('alice')
        self.click('🍔 BiteBox')
        self.assertEqual(self.app.session_state['trolley'], {1: 1})
        self.click('Checkout')
        self.assertEqual(self.app.dataframe[0].value['Order'].tolist(), ['#1'])

    def test_forgot_password_flow(self):
        self.register('alice')
        self.open_account()
        self.click('Forgot password?')
        self.fill('Email address or username', 'alice@example.com')
        self.click('Send reset link')
        import hashlib, secrets
        with closing(connect(self.client.app.state.database_path)) as connection, connection:
            token = secrets.token_urlsafe(32)
            thash = hashlib.sha256(token.encode()).hexdigest()
            user_id = connection.execute("SELECT id FROM users WHERE username = 'alice'").fetchone()[0]
            connection.execute('INSERT INTO password_resets (token_hash, user_id, expires_at) VALUES (?, ?, ?)',
                               (thash, user_id, 9999999999.0))
        self.app.query_params['reset_token'] = token
        self.app.run()
        new_pwd = PASSWORD + 'Reset1!'
        self.fill('New password', new_pwd)
        self.fill('Confirm new password', new_pwd)
        self.click('Reset Password')
        self.assertTrue(any('reset successfully' in notice.value.lower() for notice in self.app.success))
        self.login('alice', new_pwd)
        self.assertTrue(any(button.label == 'Sign out' for button in self.app.button))

    def test_unverified_user_login_redirects_to_verification_screen(self):
        self.open_registration()
        self.fill('Choose a username', 'unverified')
        self.fill('Email address', 'unverified@example.com')
        self.fill('First name', 'Un')
        self.fill('Surname', 'Verified')
        self.fill('Phone number', '+1234567890')
        self.fill('Choose a password', PASSWORD)
        self.fill('Confirm password', PASSWORD)
        self.click('Create account')
        # Simulate user clicking back to sign in
        self.click('Back to sign in')
        self.fill('Account username or email', 'unverified')
        self.fill('Account password', PASSWORD)
        self.click('Sign in')
        # Should be redirected to verify screen
        self.assertEqual(self.app.session_state['account_page'], 'verify')
        self.assertEqual(self.app.session_state['verification_step'], 'enter_code')
        self.assertEqual(self.app.session_state['pending_verification_email'], 'unverified')
        self.assertTrue(any('verify your email' in notice.value.lower() for notice in self.app.success))

        # Can now enter code and verify
        code = self.latest_verification_code('unverified@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')
        self.login('unverified')
        self.assertTrue(any(button.label == 'Sign out' for button in self.app.button))

    def test_resend_verification_code_and_change_email(self):
        self.open_registration()
        self.fill('Choose a username', 'resender')
        self.fill('Email address', 'resender@example.com')
        self.fill('First name', 'Re')
        self.fill('Surname', 'Sender')
        self.fill('Phone number', '+1234567890')
        self.fill('Choose a password', PASSWORD)
        self.fill('Confirm password', PASSWORD)
        self.click('Create account')

        # Test resend verification code
        self.click('Resend verification code')
        self.assertEqual(self.app.session_state['verification_step'], 'enter_code')

        # Test change email address or username button
        self.click('Change email address or username')
        self.assertEqual(self.app.session_state['verification_step'], 'request_code')
        self.fill('Email address or username', 'resender@example.com')
        self.click('Send code')
        self.assertEqual(self.app.session_state['verification_step'], 'enter_code')

        code = self.latest_verification_code('resender@example.com')
        self.fill('Verification code', code)
        self.click('Verify Email')
        self.login('resender')
        self.assertTrue(any(button.label == 'Sign out' for button in self.app.button))

    def test_password_validation_and_change(self):
        self.open_registration()
        self.fill('First name', 'Alice')
        self.fill('Surname', 'User')
        self.fill('Email address', 'alice@example.com')
        self.fill('Phone number', '+1234567890')
        self.fill('Choose a username', 'alice')
        self.fill('Choose a password', 'short')
        self.fill('Confirm password', 'short')
        self.click('Create account')
        self.assertEqual(self.app.error[0].value, 'Use a password between 8 and 128 characters.')
        self.register('alice')
        self.login('alice')
        old_token = self.app.session_state['account_session']['token']
        new_pass = PASSWORD + 'New1!'
        self.fill('Current password', PASSWORD)
        self.fill('New password', new_pass)
        self.fill('Confirm new password', new_pass)
        self.click('Update password')
        self.assertEqual(self.client.get('/auth/me', headers={'Authorization': 'Bearer ' + old_token}).status_code, 401)
        self.assertTrue(any(button.label == 'Sign in' for button in self.app.button))
        self.login('alice', new_pass)
        self.assertTrue(any(button.label == 'Sign out' for button in self.app.button))

    def test_dedicated_admin_sign_in_option(self):
        # Open via dedicated Admin Sign In button on storefront
        self.app.button(key='open_admin_login').click().run()
        self.assertEqual(self.app.session_state['sign_in_role'], 'admin')

        # Register a customer to test access restriction on the Staff and Admin forms
        self.register('customer1')

        # Try signing in with customer credentials into Staff portal
        self.select_sign_in_tab('Staff Sign In', 'staff')
        self.fill('Staff username or email', 'customer1')
        self.fill('Staff password', PASSWORD)
        self.click('Sign in as Staff')
        self.assertTrue(any('staff accounts only' in err.value.lower() for err in self.app.error))
        self.assertNotIn('account_session', self.app.session_state)

        # Try signing in with customer credentials into Admin portal
        self.select_sign_in_tab('Administrator Sign In', 'admin')
        self.fill('Admin username or email', 'customer1')
        self.fill('Admin password', PASSWORD)
        self.click('Sign in as Administrator')
        self.assertTrue(any('administrator accounts only' in err.value.lower() for err in self.app.error))
        self.assertNotIn('account_session', self.app.session_state)

        # Now sign in with real administrator credentials
        self.fill('Admin username or email', 'owner')
        self.fill('Admin password', PASSWORD)
        self.click('Sign in as Administrator')
        self.assertIn('account_session', self.app.session_state)
        self.assertEqual(self.app.session_state['account_session']['user']['role'], 'admin')
        self.assertTrue(any(button.label == 'Sign out' for button in self.app.button))


if __name__ == '__main__':
    unittest.main()
