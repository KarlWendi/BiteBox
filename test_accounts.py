"""Account ownership, permissions and session lifecycle regression tests."""
import os
import re
import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from fastapi.testclient import TestClient

from api import create_app
from database import connect, initialise_database

PASSWORD = 'Pass123!word_12345'
ADMIN_PASSCODE = 'AdminPass123!'


class AccountTests(unittest.TestCase):
    def latest_verification_code(self, email):
        for recipient, subject, body in reversed(self.sent_emails):
            if recipient == email and 'Verification' in subject:
                match = re.search(r'\b(\d{6})\b', body)
                if match:
                    return match.group(1)
        self.fail(f'No verification code sent to {email}')

    def test_invitation_permissions_single_use_and_private_storage(self):
        self.register('customer')
        customer = self.login('customer')
        for headers, status in [({}, 401), (customer, 403)]:
            self.assertEqual(self.client.post('/admin/invitations', headers=headers).status_code, status)
        invitation = self.client.post('/admin/invitations', headers=self.admin).json()
        self.assertNotIn('token', self.client.get('/admin/invitations', headers=self.admin).json()[0])
        with closing(connect(self.path)) as connection:
            stored = connection.execute('SELECT token_hash FROM admin_invitations').fetchone()[0]
        self.assertNotEqual(stored, invitation['token'])
        body = {
            'token': invitation['token'], 'username': 'newadmin', 'password': PASSWORD,
            'name': 'New', 'surname': 'Admin', 'email': 'newadmin@example.com',
            'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE
        }
        response = self.client.post('/auth/accept-invitation', json=body)
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        self.assertEqual(data['role'], 'admin')
        code = self.latest_verification_code('newadmin@example.com')
        self.client.post('/auth/verify-email', json={'username_or_email': 'newadmin', 'code': code})
        self.assertEqual(self.client.get('/admin/users', headers=self.login('newadmin')).status_code, 200)
        body['username'] = 'anotheradmin'
        self.assertEqual(self.client.post('/auth/accept-invitation', json=body).status_code, 400)

    def test_expired_revoked_and_duplicate_username_invitations(self):
        for condition in ('expired', 'revoked'):
            invite = self.client.post('/admin/invitations', headers=self.admin).json()
            if condition == 'expired':
                with closing(connect(self.path)) as connection, connection:
                    connection.execute('UPDATE admin_invitations SET expires_at = 0 WHERE id = ?', (invite['id'],))
            else:
                self.assertEqual(self.client.delete(f"/admin/invitations/{invite['id']}", headers=self.admin).status_code, 200)
            self.assertEqual(self.client.post('/auth/accept-invitation', json={
                'token': invite['token'], 'username': 'newadmin', 'password': PASSWORD,
                'name': 'New', 'surname': 'Admin', 'email': 'newadmin@example.com',
                'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE}).status_code, 400)
        invite = self.client.post('/admin/invitations', headers=self.admin).json()
        body = {
            'token': invite['token'], 'username': 'owner', 'password': PASSWORD,
            'name': 'New', 'surname': 'Admin', 'email': 'owner@example.com',
            'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE
        }
        self.assertEqual(self.client.post('/auth/accept-invitation', json=body).status_code, 409)
        body['username'] = 'newadmin'
        body['email'] = 'newadmin@example.com'
        res = self.client.post('/auth/accept-invitation', json=body)
        self.assertEqual(res.status_code, 201)

    def test_concurrent_acceptance_creates_only_one_admin(self):
        invite = self.client.post('/admin/invitations', headers=self.admin).json()
        def accept(username):
            return self.client.post('/auth/accept-invitation', json={
                'token': invite['token'], 'username': username, 'password': PASSWORD,
                'name': 'New', 'surname': 'Admin', 'email': f'{username}@example.com',
                'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE}).status_code
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(accept, ['firstadmin', 'secondadmin']))
        self.assertEqual(sorted(results), [201, 400])

    def setUp(self):
        self.sent_emails = []
        self.enterContext(patch('accounts.send_email', side_effect=lambda *args: self.sent_emails.append(args)))
        self.enterContext(patch.dict(os.environ, {
            'TAKEAWAY_ADMIN_USERNAME': 'owner', 'TAKEAWAY_ADMIN_PASSWORD': PASSWORD,
            'TAKEAWAY_ADMIN_PASSCODE': ADMIN_PASSCODE,
        }))
        folder = self.enterContext(TemporaryDirectory())
        self.path = Path(folder) / 'accounts.db'
        self.client = self.enterContext(TestClient(create_app(self.path)))
        self.admin = self.login('owner')

    def login(self, username_or_email, password=PASSWORD):
        response = self.client.post('/auth/login', json={'username': username_or_email, 'password': password})
        self.assertEqual(response.status_code, 200, response.text)
        return {'Authorization': 'Bearer ' + response.json()['token']}

    def register(self, username, verify=True):
        response = self.client.post('/auth/register', json={
            'username': username, 'password': PASSWORD,
            'name': 'Test', 'surname': 'User',
            'email': f'{username}@example.com', 'phone_number': '+1234567890'
        })
        self.assertEqual(response.status_code, 201, response.text)
        data = response.json()
        if verify:
            code = self.latest_verification_code(f'{username.strip().lower()}@example.com')
            self.client.post('/auth/verify-email', json={
                'username_or_email': username, 'code': code
            })
        return data

    def test_registration_normalisation_hashing_and_no_role_escalation(self):
        user = self.register('Alice')
        self.assertEqual(user['username'], 'alice')
        self.assertEqual(user['role'], 'customer')
        self.assertEqual(user['name'], 'Test')
        self.assertEqual(user['surname'], 'User')
        self.assertEqual(user['email'], 'alice@example.com')
        self.assertEqual(user['phone_number'], '+1234567890')
        self.assertNotIn('password_hash', user)
        self.assertEqual(self.client.post('/auth/register', json={
            'username': 'ALICE', 'password': PASSWORD,
            'name': 'Test', 'surname': 'User',
            'email': 'alice@example.com', 'phone_number': '+1234567890'
        }).status_code, 409)
        self.assertEqual(self.client.post('/auth/register', json={
            'username': 'hacker', 'password': PASSWORD, 'role': 'admin',
            'name': 'Test', 'surname': 'User',
            'email': 'hacker@example.com', 'phone_number': '+1234567890'
        }).status_code, 422)
        self.assertEqual(self.client.post('/auth/register', json={
            'username': 'short', 'password': '123',
            'name': 'Test', 'surname': 'User',
            'email': 'short@example.com', 'phone_number': '+1234567890'
        }).status_code, 422)
        with closing(connect(self.path)) as connection:
            stored = connection.execute('SELECT password_hash FROM users WHERE id = ?', (user['id'],)).fetchone()[0]
        self.assertNotIn(PASSWORD, stored)
        self.assertNotEqual(stored, PASSWORD)
        self.assertEqual(self.client.get('/auth/me', headers=self.login('ALICE')).json()['id'], user['id'])
        # Also test login with email
        self.assertEqual(self.client.get('/auth/me', headers=self.login('alice@example.com')).json()['id'], user['id'])

    def test_role_specific_login_endpoints_enforce_account_type(self):
        self.register('customer')

        customer_login = self.client.post('/auth/customer-login', json={
            'username': 'customer', 'password': PASSWORD
        })
        admin_login = self.client.post('/auth/admin-login', json={
            'username': 'customer', 'password': PASSWORD
        })
        owner_customer_login = self.client.post('/auth/customer-login', json={
            'username': 'owner', 'password': PASSWORD
        })
        owner_admin_login = self.client.post('/auth/admin-login', json={
            'username': 'owner', 'password': PASSWORD
        })

        self.assertEqual(customer_login.status_code, 200)
        self.assertEqual(admin_login.status_code, 403)
        self.assertEqual(owner_customer_login.status_code, 403)
        self.assertEqual(owner_admin_login.status_code, 200)

    def test_order_history_is_owned_and_persistent(self):
        self.register('alice')
        self.register('bob')
        alice, bob = self.login('alice'), self.login('bob')
        self.client.post('/orders', headers=alice, json={'item_id': 1, 'quantity': 1})
        self.client.post('/checkout', headers=bob, json={'items': [{'item_id': 2, 'quantity': 1}]})
        self.client.post('/orders', json={'item_id': 3, 'quantity': 1})
        self.assertEqual([o['id'] for o in self.client.get('/me/orders', headers=alice).json()], [1])
        self.assertEqual([o['id'] for o in self.client.get('/me/orders', headers=bob).json()], [2])
        self.assertEqual(self.client.get('/me/orders').status_code, 401)
        self.assertEqual(self.client.post('/checkout', headers=alice, json={'items': [{'item_id': 1, 'quantity': 1}], 'customer_id': 3}).status_code, 422)
        with TestClient(create_app(self.path)) as restarted:
            self.assertEqual(len(restarted.get('/me/orders', headers=alice).json()), 1)

    def test_customers_cannot_access_staff_or_admin_controls(self):
        self.register('alice')
        alice = self.login('alice')
        for method, url, body in [
            ('GET', '/orders', None), ('GET', '/queue', None), ('GET', '/staff/session', None),
            ('PATCH', '/orders/1/status', {'status': 'preparing'}),
            ('GET', '/admin/users', None),
            ('POST', '/admin/staff', {'username': 'helper', 'password': PASSWORD, 'name': 'Help', 'surname': 'Er', 'email': 'helper@example.com', 'phone_number': '+1234567890'}),
            ('PATCH', '/admin/menu/1', {'stock': 999}),
            ('PATCH', '/admin/users/1', {'active': False}),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.request(method, url, headers=alice, json=body).status_code, 403)

    def test_admin_creates_staff_and_staff_has_only_kitchen_controls(self):
        response = self.client.post('/admin/staff', headers=self.admin, json={
            'username': 'helper', 'password': PASSWORD,
            'name': 'Help', 'surname': 'Er', 'email': 'helper@example.com', 'phone_number': '+1234567890'
        })
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data['role'], 'staff')
        self.client.post('/auth/request-verification-code', json={'username_or_email': 'helper'})
        code = self.latest_verification_code('helper@example.com')
        self.client.post('/auth/verify-email', json={'username_or_email': 'helper', 'code': code})
        staff = self.login('helper')
        self.client.post('/orders', json={'item_id': 1, 'quantity': 1})
        self.assertEqual(self.client.get('/orders', headers=staff).status_code, 200)
        self.assertEqual(self.client.get('/queue', headers=staff).status_code, 200)
        self.assertEqual(self.client.patch('/orders/1/status', headers=staff, json={'status': 'preparing'}).status_code, 200)
        self.assertEqual(self.client.get('/admin/users', headers=staff).status_code, 403)
        self.assertEqual(self.client.patch('/admin/menu/1', headers=staff, json={'stock': 30}).status_code, 403)
        self.assertEqual(self.client.post('/admin/staff', headers=staff, json={'username': 'another', 'password': PASSWORD, 'name': 'A', 'surname': 'B', 'email': 'another@example.com', 'phone_number': '+1234567890'}).status_code, 403)
        self.assertEqual(self.client.patch('/admin/menu/1', headers=self.admin, json={'stock': 30}).status_code, 200)
        self.assertEqual(self.client.get('/menu').json()[0]['stock'], 30)
        self.assertEqual(self.client.patch('/admin/menu/1', headers=self.admin, json={'stock': -1}).status_code, 422)

    def test_disable_revokes_sessions_and_cannot_disable_admin(self):
        user = self.register('alice')
        alice = self.login('alice')
        url = f"/admin/users/{user['id']}"
        self.assertEqual(self.client.patch(url, headers=self.admin, json={'active': False}).status_code, 200)
        self.assertEqual(self.client.get('/auth/me', headers=alice).status_code, 401)
        self.assertEqual(self.client.post('/auth/login', json={'username': 'alice', 'password': PASSWORD}).status_code, 401)
        self.client.patch(url, headers=self.admin, json={'active': True})
        self.assertEqual(self.client.get('/auth/me', headers=alice).status_code, 401)
        self.login('alice')
        self.assertEqual(self.client.patch('/admin/users/1', headers=self.admin, json={'active': False}).status_code, 409)

    def test_logout_expiry_and_invalid_tokens(self):
        self.register('alice')
        alice = self.login('alice')
        self.assertEqual(self.client.post('/auth/logout', headers=alice).status_code, 200)
        self.assertEqual(self.client.get('/auth/me', headers=alice).status_code, 401)
        alice = self.login('alice')
        with closing(connect(self.path)) as connection, connection:
            connection.execute('UPDATE sessions SET expires_at = 0')
        for headers in [alice, {'Authorization': 'Bearer invalid'}]:
            self.assertEqual(self.client.get('/auth/me', headers=headers).status_code, 401)
            self.assertEqual(self.client.post('/orders', headers=headers, json={'item_id': 1, 'quantity': 1}).status_code, 401)

    def test_password_change_revokes_all_sessions(self):
        self.register('alice')
        first, second = self.login('alice'), self.login('alice')
        new_pass = PASSWORD + 'New1!'
        self.assertEqual(self.client.post('/auth/password', headers=first, json={'current_password': 'wrong', 'new_password': new_pass}).status_code, 401)
        self.assertEqual(self.client.post('/auth/password', headers=first, json={'current_password': PASSWORD, 'new_password': new_pass}).status_code, 200)
        for headers in [first, second]:
            self.assertEqual(self.client.get('/auth/me', headers=headers).status_code, 401)
        self.assertEqual(self.client.post('/auth/login', json={'username': 'alice', 'password': PASSWORD}).status_code, 401)
        self.login('alice', new_pass)

    def test_password_reset_flow(self):
        self.register('alice')
        req = self.client.post('/auth/request-password-reset', json={'username_or_email': 'alice@example.com'})
        self.assertEqual(req.status_code, 200)
        self.assertTrue(req.json()['sent'])

        with closing(connect(self.path)) as connection:
            token_hash = connection.execute('SELECT token_hash FROM password_resets ORDER BY id DESC LIMIT 1').fetchone()[0]

        import hashlib, secrets
        # Verify token confirmation
        with closing(connect(self.path)) as connection, connection:
            token = secrets.token_urlsafe(32)
            thash = hashlib.sha256(token.encode()).hexdigest()
            user_id = connection.execute("SELECT id FROM users WHERE username = 'alice'").fetchone()[0]
            connection.execute('INSERT INTO password_resets (token_hash, user_id, expires_at) VALUES (?, ?, ?)',
                               (thash, user_id, 9999999999.0))

        new_pwd = PASSWORD + 'Reset1!'
        confirm = self.client.post('/auth/confirm-password-reset', json={
            'token': token,
            'new_password': new_pwd
        })
        self.assertEqual(confirm.status_code, 200)
        self.assertTrue(confirm.json()['reset'])

        self.assertEqual(self.client.post('/auth/login', json={'username': 'alice', 'password': PASSWORD}).status_code, 401)
        self.login('alice', new_pwd)

    def test_login_is_rate_limited(self):
        for _ in range(10):
            self.assertEqual(self.client.post('/auth/login', json={'username': 'unknown', 'password': 'wrong'}).status_code, 401)
        self.assertEqual(self.client.post('/auth/login', json={'username': 'unknown', 'password': 'wrong'}).status_code, 429)

    def test_admin_can_verify_user_email_via_patch(self):
        user = self.register('unverified', verify=False)
        self.assertEqual(self.client.post('/auth/login', json={'username': 'unverified', 'password': PASSWORD}).status_code, 401)
        res = self.client.patch(f"/admin/users/{user['id']}", headers=self.admin, json={'email_verified': True})
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()['email_verified'])
        self.login('unverified')

    def test_user_can_delete_own_account_and_admin_can_delete_users(self):
        user = self.register('deleteme')
        user_auth = self.login('deleteme')
        self.assertEqual(self.client.delete('/auth/me', headers=user_auth).status_code, 200)
        self.assertEqual(self.client.get('/auth/me', headers=user_auth).status_code, 401)
        self.assertEqual(self.client.post('/auth/login', json={'username': 'deleteme', 'password': PASSWORD}).status_code, 401)

        other = self.register('adminwilldelete')
        self.assertEqual(self.client.delete(f"/admin/users/{other['id']}", headers=self.admin).status_code, 200)
        self.assertEqual(self.client.post('/auth/login', json={'username': 'adminwilldelete', 'password': PASSWORD}).status_code, 401)

    def test_bootstrap_does_not_overwrite_password_or_promote_customer(self):
        self.register('alice')
        with patch.dict(os.environ, {'TAKEAWAY_ADMIN_USERNAME': 'alice'}):
            with self.assertRaisesRegex(ValueError, 'non-admin'):
                initialise_database(self.path)
        with patch.dict(os.environ, {'TAKEAWAY_ADMIN_PASSWORD': PASSWORD + 'different'}):
            initialise_database(self.path)
        self.login('owner')
        with closing(connect(self.path)) as connection:
            self.assertEqual(connection.execute("SELECT role FROM users WHERE username = 'alice'").fetchone()[0], 'customer')

    def test_accept_invitation_fails_closed_without_passcode_env(self):
        invite = self.client.post('/admin/invitations', headers=self.admin).json()
        with patch.dict(os.environ, {'TAKEAWAY_ADMIN_PASSCODE': ''}):
            res = self.client.post('/auth/accept-invitation', json={
                'token': invite['token'], 'username': 'noadmin', 'password': PASSWORD,
                'name': 'No', 'surname': 'Admin', 'email': 'noadmin@example.com',
                'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE,
            })
        self.assertEqual(res.status_code, 403)

    def test_verification_codes_are_hashed_invalidated_on_resend_and_rate_limited(self):
        user = self.register('veruser', verify=False)
        first_code = self.latest_verification_code('veruser@example.com')
        with closing(connect(self.path)) as connection:
            stored = connection.execute(
                'SELECT code FROM email_verifications WHERE user_id = ?', (user['id'],)
            ).fetchone()[0]
        self.assertNotEqual(stored, first_code)
        self.assertEqual(len(stored), 64)

        self.client.post('/auth/request-verification-code', json={'username_or_email': 'veruser'})
        second_code = self.latest_verification_code('veruser@example.com')
        self.assertEqual(self.client.post('/auth/verify-email', json={
            'username_or_email': 'veruser', 'code': first_code
        }).status_code, 400)
        self.assertEqual(self.client.post('/auth/verify-email', json={
            'username_or_email': 'veruser', 'code': second_code
        }).status_code, 200)

        for _ in range(10):
            res = self.client.post('/auth/verify-email', json={'username_or_email': 'ghost', 'code': '000000'})
            self.assertEqual(res.status_code, 400)
        self.assertEqual(self.client.post('/auth/verify-email', json={
            'username_or_email': 'ghost', 'code': '000000'
        }).status_code, 429)

    def test_verification_and_reset_requests_do_not_enumerate_accounts(self):
        self.register('known')
        self.register('unverified', verify=False)

        unknown_verify = self.client.post('/auth/request-verification-code', json={'username_or_email': 'missing'})
        known_verify = self.client.post('/auth/request-verification-code', json={'username_or_email': 'known'})
        unverified_verify = self.client.post('/auth/request-verification-code', json={'username_or_email': 'unverified'})
        self.assertEqual(unknown_verify.status_code, 200)
        self.assertEqual(unknown_verify.json(), known_verify.json())
        self.assertEqual(unknown_verify.json(), unverified_verify.json())

        unknown_reset = self.client.post('/auth/request-password-reset', json={'username_or_email': 'missing'})
        known_reset = self.client.post('/auth/request-password-reset', json={'username_or_email': 'known'})
        self.assertEqual(unknown_reset.status_code, 200)
        self.assertEqual(unknown_reset.json(), known_reset.json())
        self.assertNotIn('email', known_reset.json())

    def test_send_email_does_not_print_secrets_by_default(self):
        import io
        from contextlib import redirect_stdout
        from accounts import send_email

        buf = io.StringIO()
        with patch.dict(os.environ, {'SMTP_HOST': '', 'TAKEAWAY_DEV_LOG_EMAILS': ''}):
            with redirect_stdout(buf):
                send_email('alice@example.com', 'Subject', 'Secret code: 123456')
        self.assertEqual(buf.getvalue(), '')

    def test_delete_account_with_orders_resets_and_invitations(self):
        self.register('buyer')
        buyer_auth = self.login('buyer')
        order = self.client.post('/checkout', headers=buyer_auth, json={
            'items': [{'item_id': 1, 'quantity': 1}],
            'idempotency_key': 'buyer-order-token-12345',
        }).json()
        self.client.post('/auth/request-password-reset', json={'username_or_email': 'buyer'})
        self.assertEqual(self.client.delete('/auth/me', headers=buyer_auth).status_code, 200)
        with closing(connect(self.path)) as connection:
            row = connection.execute('SELECT customer_id FROM orders WHERE id = ?', (order['order_id'],)).fetchone()
        self.assertIsNone(row['customer_id'])

        invite = self.client.post('/admin/invitations', headers=self.admin).json()
        self.client.post('/auth/accept-invitation', json={
            'token': invite['token'], 'username': 'secondadmin', 'password': PASSWORD,
            'name': 'Second', 'surname': 'Admin', 'email': 'secondadmin@example.com',
            'phone_number': '+1234567890', 'admin_passcode': ADMIN_PASSCODE,
        })
        code = self.latest_verification_code('secondadmin@example.com')
        self.client.post('/auth/verify-email', json={'username_or_email': 'secondadmin', 'code': code})
        second_auth = self.login('secondadmin')
        self.client.post('/admin/invitations', headers=second_auth)
        self.assertEqual(self.client.delete('/auth/me', headers=second_auth).status_code, 200)

    def test_logout_requires_bearer_scheme(self):
        self.register('alice')
        alice = self.login('alice')
        token = alice['Authorization'].split(' ', 1)[1]
        self.client.post('/auth/logout', headers={'Authorization': f'Basic {token}'})
        self.assertEqual(self.client.get('/auth/me', headers=alice).status_code, 200)
        self.client.post('/auth/logout', headers=alice)
        self.assertEqual(self.client.get('/auth/me', headers=alice).status_code, 401)

    def test_staff_login_enforces_role(self):
        self.register('alice')
        res = self.client.post('/admin/staff', headers=self.admin, json={
            'username': 'cook', 'password': PASSWORD,
            'name': 'Cookie', 'surname': 'Chef', 'email': 'cook@example.com', 'phone_number': '+1234567890',
        })
        self.assertEqual(res.status_code, 201)
        code = self.latest_verification_code('cook@example.com')
        self.client.post('/auth/verify-email', json={'username_or_email': 'cook', 'code': code})
        self.assertEqual(self.client.post('/auth/staff-login', json={'username': 'cook', 'password': PASSWORD}).status_code, 200)
        self.assertEqual(self.client.post('/auth/customer-login', json={'username': 'cook', 'password': PASSWORD}).status_code, 403)
        self.assertEqual(self.client.post('/auth/admin-login', json={'username': 'cook', 'password': PASSWORD}).status_code, 403)
        self.assertEqual(self.client.post('/auth/staff-login', json={'username': 'alice', 'password': PASSWORD}).status_code, 403)
        self.assertEqual(self.client.post('/auth/staff-login', json={'username': 'owner', 'password': PASSWORD}).status_code, 403)

    def test_concurrent_password_reset_allows_only_one_use(self):
        import hashlib, secrets
        self.register('alice')
        with closing(connect(self.path)) as connection, connection:
            token = secrets.token_urlsafe(32)
            user_id = connection.execute("SELECT id FROM users WHERE username = 'alice'").fetchone()[0]
            connection.execute(
                'INSERT INTO password_resets (token_hash, user_id, expires_at) VALUES (?, ?, ?)',
                (hashlib.sha256(token.encode()).hexdigest(), user_id, 9999999999.0),
            )
        new_pwd = PASSWORD + 'Race1!'
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda _: self.client.post('/auth/confirm-password-reset', json={'token': token, 'new_password': new_pwd}).status_code,
                range(2),
            ))
        self.assertEqual(sorted(results), [200, 400])

    def test_concurrent_verify_email_allows_only_one_use(self):
        self.register('raceuser', verify=False)
        code = self.latest_verification_code('raceuser@example.com')
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(
                lambda _: self.client.post('/auth/verify-email', json={'username_or_email': 'raceuser', 'code': code}).status_code,
                range(2),
            ))
        self.assertEqual(sorted(results), [200, 400])

    def test_admin_email_status_and_test_email_endpoints(self):
        self.register('customer')
        customer = self.login('customer')
        for headers, expected in [({}, 401), (customer, 403)]:
            self.assertEqual(self.client.get('/admin/email-status', headers=headers).status_code, expected)
            self.assertEqual(self.client.post('/admin/test-email', headers=headers).status_code, expected)

        with patch.dict(os.environ, {'SMTP_HOST': '', 'SMTP_USER': '', 'SMTP_PASS': '', 'SMTP_PORT': ''}):
            status = self.client.get('/admin/email-status', headers=self.admin)
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json()['configured'])
        self.assertEqual(status.json()['missing'], ['SMTP_HOST', 'SMTP_USER', 'SMTP_PASS'])
        self.assertEqual(status.json()['port'], 587)

        with patch.dict(os.environ, {
            'SMTP_HOST': 'smtp.secret.internal',
            'SMTP_USER': 'secret-user',
            'SMTP_PASS': 'secret-pass',
            'SMTP_FROM': 'noreply@bitebox.example',
            'SMTP_PORT': '465',
        }):
            status = self.client.get('/admin/email-status', headers=self.admin)
        payload = status.json()
        self.assertTrue(payload['configured'])
        self.assertTrue(payload['use_ssl'])
        self.assertTrue(payload['custom_sender'])
        self.assertNotIn('secret', str(payload))

        test_res = self.client.post('/admin/test-email', headers=self.admin)
        self.assertEqual(test_res.status_code, 200)
        self.assertTrue(test_res.json()['sent'])
        self.assertEqual(self.sent_emails[-1][0], 'owner@example.com')


class SmtpTests(unittest.TestCase):
    def test_send_email_supports_starttls_ssl_custom_from_and_bad_ports(self):
        import io
        import smtplib
        from contextlib import redirect_stdout
        from unittest.mock import MagicMock
        from accounts import SMTP_TIMEOUT_SECONDS, send_email

        starttls_server = MagicMock()
        starttls_ctx = MagicMock()
        starttls_ctx.__enter__.return_value = starttls_server
        with patch.dict(os.environ, {
            'SMTP_HOST': 'smtp.example.com',
            'SMTP_PORT': '',
            'SMTP_USER': 'apikey',
            'SMTP_PASS': 'secret-pass',
            'SMTP_FROM': 'noreply@bitebox.example',
        }):
            with patch.object(smtplib, 'SMTP', return_value=starttls_ctx) as smtp_cls:
                result = send_email('alice@example.com', 'Verify', 'Code 123456')
        self.assertEqual(result, {'sent': True, 'error': None})
        smtp_cls.assert_called_once_with('smtp.example.com', 587, timeout=SMTP_TIMEOUT_SECONDS)
        starttls_server.starttls.assert_called_once()
        starttls_server.login.assert_called_once_with('apikey', 'secret-pass')
        sent_from, sent_to, raw_msg = starttls_server.sendmail.call_args.args
        self.assertEqual(sent_from, 'noreply@bitebox.example')
        self.assertEqual(sent_to, ['alice@example.com'])
        self.assertIn('From: noreply@bitebox.example', raw_msg)

        ssl_server = MagicMock()
        ssl_ctx = MagicMock()
        ssl_ctx.__enter__.return_value = ssl_server
        with patch.dict(os.environ, {
            'SMTP_HOST': 'smtp.example.com',
            'SMTP_PORT': '465',
            'SMTP_USER': 'mailer@bitebox.example',
            'SMTP_PASS': 'secret-pass',
            'SMTP_FROM': '',
        }):
            with patch.object(smtplib, 'SMTP_SSL', return_value=ssl_ctx) as ssl_cls:
                result = send_email('bob@example.com', 'Reset', 'Token')
        self.assertEqual(result, {'sent': True, 'error': None})
        ssl_cls.assert_called_once_with('smtp.example.com', 465, timeout=SMTP_TIMEOUT_SECONDS)
        ssl_server.starttls.assert_not_called()
        ssl_server.sendmail.assert_called_once()

        with patch.dict(os.environ, {
            'SMTP_HOST': 'smtp.example.com',
            'SMTP_PORT': 'not-a-number',
            'SMTP_USER': 'mailer@bitebox.example',
            'SMTP_PASS': 'secret-pass',
        }):
            invalid = send_email('bob@example.com', 'Test', 'Body')
        self.assertFalse(invalid['sent'])
        self.assertIn('SMTP_PORT', invalid['error'])

        buf = io.StringIO()
        with patch.dict(os.environ, {
            'SMTP_HOST': 'smtp.example.com',
            'SMTP_PORT': '587',
            'SMTP_USER': 'mailer@bitebox.example',
            'SMTP_PASS': 'super-secret-password',
        }):
            with patch.object(smtplib, 'SMTP', side_effect=smtplib.SMTPAuthenticationError(535, b'bad auth')):
                with redirect_stdout(buf):
                    failed = send_email('bob@example.com', 'Test', 'Sensitive 987654')
        self.assertEqual(failed, {'sent': False, 'error': 'SMTPAuthenticationError'})
        self.assertNotIn('987654', buf.getvalue())
        self.assertNotIn('super-secret-password', buf.getvalue())
