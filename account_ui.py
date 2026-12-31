"""Account sign-in, profile controls and administrator tools."""
import streamlit as st
import os
import re
import time
from datetime import datetime, timezone
from urllib.parse import urlencode
import web_client
from web_client import APIError


def account_headers():
    session = st.session_state.get('account_session')
    return {'Authorization': 'Bearer ' + session['token']} if session else {}


def clear_account():
    for key in ('account_session', 'tracking_codes', 'staff_auth', 'staff_expires', 'trolley', 'created_invitation', 'admin_invite_token', 'sign_in_role', 'sign_in_role_selector'):
        st.session_state.pop(key, None)


def valid_registration(username, password, confirm, name, surname, email, phone_number):
    if not re.fullmatch(r'[a-z0-9][a-z0-9_.-]{2,39}', username.strip().lower()):
        st.error('Choose a username with 3–40 characters. Start with a letter or number; use only letters, numbers, dots, hyphens or underscores.')
        return False
    if not name.strip() or not surname.strip():
        st.error('Please enter your first name and surname.')
        return False
    if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email.strip().lower()):
        st.error('Please enter a valid email address.')
        return False
    if not re.fullmatch(r'\+?[0-9\s\-\(\)]{7,20}', phone_number.strip()):
        st.error('Please enter a valid phone number.')
        return False
    if not (8 <= len(password) <= 128):
        st.error('Use a password between 8 and 128 characters.')
        return False
    if not re.search(r'[A-Z]', password):
        st.error('Password must contain at least one uppercase letter.')
        return False
    if not re.search(r'[a-z]', password):
        st.error('Password must contain at least one lowercase letter.')
        return False
    if not re.search(r'[0-9]', password):
        st.error('Password must contain at least one digit.')
        return False
    if not re.search(r'[^a-zA-Z0-9]', password):
        st.error('Password must contain at least one special character.')
        return False
    if password != confirm:
        st.error('The passwords do not match.')
        return False
    return True


def show_forgot_password():
    st.subheader('Forgot password')

    reset_token = st.session_state.get('reset_password_token')

    if reset_token:
        st.caption('Enter your new password below.')
        with st.form('confirm_reset_form'):
            new_password = st.text_input('New password', type='password', help='At least 8 characters with upper, lower, digit and special char.')
            confirm_password = st.text_input('Confirm new password', type='password')
            if st.form_submit_button('Reset Password'):
                if new_password != confirm_password:
                    st.error('The passwords do not match.')
                else:
                    try:
                        res = web_client.request_api('POST', '/auth/confirm-password-reset', json={
                            'token': reset_token,
                            'new_password': new_password
                        })
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state.pop('reset_password_token', None)
                        st.session_state['account_notice'] = res.get('message', 'Password reset successfully. You may now sign in.')
                        st.session_state['account_page'] = True
                        st.rerun()
    else:
        sent_notice = st.session_state.get('reset_email_sent_notice')
        if sent_notice:
            st.info(sent_notice)
        st.caption('Enter your registered email address or username to receive a password reset link.')
        with st.form('request_reset_form'):
            email = st.text_input('Email address or username')
            if st.form_submit_button('Send reset link'):
                if not email.strip():
                    st.error('Please enter your email address or username.')
                else:
                    try:
                        res = web_client.request_api('POST', '/auth/request-password-reset', json={
                            'username_or_email': email
                        })
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state['reset_email_sent_notice'] = res.get('message', 'If an account exists, a reset link has been sent.')
                        st.rerun()

    if st.button('Back to sign in', type='tertiary'):
        st.session_state.pop('reset_password_token', None)
        st.session_state.pop('reset_email_sent_notice', None)
        st.session_state['account_page'] = True
        st.rerun()


def show_email_verification():
    notice = st.session_state.pop('account_notice', None)
    if notice:
        st.success(notice)
    st.subheader('Verify your email address')

    prefilled_email = st.session_state.get('pending_verification_email', '')
    step = st.session_state.get('verification_step', 'request_code')

    if step == 'enter_code':
        st.info('A verification code has been sent to your email. Enter it below.')
        with st.form('verify_code_form'):
            email = st.text_input('Email address or username', value=prefilled_email)
            code = st.text_input('Verification code', value='')
            if st.form_submit_button('Verify Email'):
                if not code.strip():
                    st.error('Please enter the verification code.')
                else:
                    try:
                        res = web_client.request_api('POST', '/auth/verify-email', json={
                            'username_or_email': email.strip(),
                            'code': code.strip()
                        })
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state.pop('pending_verification_email', None)
                        st.session_state.pop('verification_step', None)
                        st.session_state['account_notice'] = res.get('message', 'Email verified successfully. You may now sign in.')
                        st.session_state['account_page'] = True
                        st.rerun()
        col_resend, col_change = st.columns(2)
        with col_resend:
            if st.button('Resend verification code', type='tertiary'):
                target_email = prefilled_email.strip()
                if not target_email:
                    st.session_state['verification_step'] = 'request_code'
                    st.rerun()
                else:
                    try:
                        res = web_client.request_api('POST', '/auth/request-verification-code', json={
                            'username_or_email': target_email
                        })
                    except APIError as error:
                        st.error(str(error))
                    else:
                        if res.get('verified'):
                            st.session_state['account_notice'] = res.get('message', 'Email address is already verified. You may sign in.')
                            st.session_state['account_page'] = True
                        else:
                            st.session_state['account_notice'] = res.get('message', f'A new verification code has been sent.')
                        st.rerun()
        with col_change:
            if st.button('Change email address or username', type='tertiary'):
                st.session_state['verification_step'] = 'request_code'
                st.rerun()
    else:
        st.caption('Enter your registered email address or username to receive a verification code.')
        with st.form('request_code_form'):
            email = st.text_input('Email address or username', value=prefilled_email)
            if st.form_submit_button('Send code'):
                if not email.strip():
                    st.error('Please enter your email address or username.')
                else:
                    try:
                        res = web_client.request_api('POST', '/auth/request-verification-code', json={
                            'username_or_email': email.strip()
                        })
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state['pending_verification_email'] = email.strip()
                        if res.get('verified'):
                            st.session_state['account_notice'] = res.get('message', 'Email address is already verified.')
                            st.session_state['account_page'] = True
                            st.rerun()
                        else:
                            st.session_state['verification_step'] = 'enter_code'
                            st.session_state['account_notice'] = res.get('message', f'A verification code has been sent.')
                            st.rerun()

    if st.button('Back to sign in', type='tertiary'):
        st.session_state.pop('pending_verification_email', None)
        st.session_state.pop('verification_step', None)
        st.session_state['account_page'] = True
        st.rerun()


def show_account():
    notice = st.session_state.pop('account_notice', None)
    if notice:
        st.success(notice)
    session = st.session_state.get('account_session')
    if session:
        try:
            user = web_client.request_api('GET', '/auth/me', headers=account_headers())
        except APIError as error:
            st.error(str(error))
            # Do not downgrade to a guest checkout after a service failure.
            if st.button('Clear sign-in on this device'):
                clear_account()
                st.rerun()
            return
        session['user'] = user
        st.write(f"Signed in as **{user['name']} {user['surname']}** (@{user['username']}) · {user['role'].title()}")
        st.caption(f"Email: {user['email']} · Phone: {user['phone_number']}")
        if st.button('Sign out'):
            try:
                web_client.request_api('POST', '/auth/logout', headers=account_headers())
            except APIError as error:
                st.error(str(error))
            else:
                clear_account()
                st.rerun()
        with st.expander('Change password'):
            with st.form('change_password', clear_on_submit=True):
                current = st.text_input('Current password', type='password')
                new = st.text_input('New password', type='password')
                confirm = st.text_input('Confirm new password', type='password')
                if st.form_submit_button('Update password'):
                    if not (8 <= len(new) <= 128):
                        st.error('Use a password between 8 and 128 characters.')
                    elif new != confirm:
                        st.error('The new passwords do not match.')
                    else:
                        try:
                            web_client.request_api('POST', '/auth/password', headers=account_headers(),
                                                   json={'current_password': current, 'new_password': new})
                        except APIError as error:
                            st.error(str(error))
                        else:
                            clear_account()
                            st.session_state['account_notice'] = 'Password updated. Please sign in again.'
                            st.rerun()
        with st.expander('Delete account'):
            st.warning('Deleting your account is permanent and cannot be undone.')
            with st.form('delete_account_form'):
                st.caption('Enter your password to confirm account termination.')
                confirm_password = st.text_input('Confirm password', type='password', key='delete_confirm_pass')
                if st.form_submit_button('Permanently delete account', type='primary'):
                    confirm_token = None
                    try:
                        confirm_session = web_client.request_api('POST', '/auth/login', json={'username': user['username'], 'password': confirm_password})
                        confirm_token = confirm_session.get('token')
                        web_client.request_api('DELETE', '/auth/me', headers=account_headers())
                    except APIError as error:
                        if confirm_token:
                            try:
                                web_client.request_api('POST', '/auth/logout', headers={'Authorization': f'Bearer {confirm_token}'})
                            except APIError:
                                pass
                        st.error(str(error))
                    else:
                        clear_account()
                        st.session_state['account_notice'] = 'Your account has been deleted.'
                        st.rerun()
        if user['role'] == 'admin':
            show_admin()
    else:
        options = ['Customer Sign In', 'Staff Sign In', 'Administrator Sign In']
        if 'sign_in_role_selector' not in st.session_state:
            role_map = {'admin': 2, 'staff': 1, 'customer': 0}
            initial_idx = role_map.get(st.session_state.get('sign_in_role'), 0)
            st.session_state['sign_in_role_selector'] = options[initial_idx]

        selected_option = st.radio(
            'Sign in mode',
            options,
            horizontal=True,
            label_visibility='collapsed',
            key='sign_in_role_selector'
        )
        if selected_option == 'Administrator Sign In':
            st.session_state['sign_in_role'] = 'admin'
        elif selected_option == 'Staff Sign In':
            st.session_state['sign_in_role'] = 'staff'
        else:
            st.session_state['sign_in_role'] = 'customer'

        if selected_option == 'Customer Sign In':
            st.subheader('Customer Sign In')
            st.caption('Sign in to view your saved orders, reorder your favourites, or track progress in real time.')
            with st.form('account_login'):
                username = st.text_input('Account username or email')
                password = st.text_input('Account password', type='password')
                if st.form_submit_button('Sign in', type='primary'):
                    try:
                        session = web_client.request_api('POST', '/auth/customer-login', json={'username': username, 'password': password})
                    except APIError as error:
                        if 'Email not verified' in str(error):
                            st.session_state['pending_verification_email'] = username.strip()
                            st.session_state['verification_step'] = 'enter_code'
                            st.session_state['account_page'] = 'verify'
                            st.session_state['account_notice'] = 'Please verify your email before signing in. Enter the verification code sent to your email.'
                            st.rerun()
                        else:
                            st.error(str(error))
                    else:
                        st.session_state['account_session'] = session
                        st.session_state.pop('staff_auth', None)
                        st.session_state.pop('staff_expires', None)
                        st.rerun()
            col1, col2 = st.columns(2)
            with col1:
                if st.button('Forgot password?', type='tertiary'):
                    st.session_state['account_page'] = 'forgot_password'
                    st.rerun()
            with col2:
                if st.button('Need to verify your email?', type='tertiary'):
                    st.session_state['account_page'] = 'verify'
                    st.rerun()
            st.caption('New to BiteBox? Create an account to save your order history.')
            if st.button("Don't have an account? Create a customer account", type='tertiary'):
                st.session_state['account_page'] = 'register'
                st.rerun()

        elif selected_option == 'Staff Sign In':
            st.subheader('Staff Sign In')
            st.caption('Sign in with your staff credentials to manage kitchen orders and the queue.')
            with st.form('staff_account_login'):
                staff_username = st.text_input('Staff username or email', key='staff_login_username')
                staff_password = st.text_input('Staff password', type='password', key='staff_login_password')
                if st.form_submit_button('Sign in as Staff', type='primary'):
                    try:
                        session = web_client.request_api('POST', '/auth/staff-login', json={'username': staff_username, 'password': staff_password})
                    except APIError as error:
                        if 'Email not verified' in str(error):
                            st.session_state['pending_verification_email'] = staff_username.strip()
                            st.session_state['verification_step'] = 'enter_code'
                            st.session_state['account_page'] = 'verify'
                            st.session_state['account_notice'] = 'Please verify your email before signing in. Enter the verification code sent to your email.'
                            st.rerun()
                        else:
                            st.error(str(error))
                    else:
                        st.session_state['account_session'] = session
                        st.session_state.pop('staff_auth', None)
                        st.session_state.pop('staff_expires', None)
                        st.session_state['account_notice'] = f"Welcome back, {session['user']['name']}! Kitchen controls are ready."
                        st.rerun()
            col_staff_pw, col_staff_vf = st.columns(2)
            with col_staff_pw:
                if st.button('Forgot password?', type='tertiary', key='staff_forgot_pwd'):
                    st.session_state['account_page'] = 'forgot_password'
                    st.rerun()
            with col_staff_vf:
                if st.button('Need to verify your email?', type='tertiary', key='staff_verify_email'):
                    st.session_state['account_page'] = 'verify'
                    st.rerun()

        else:
            st.subheader('Administrator Sign In')
            st.caption('Sign in with your administrative credentials to manage orders, inventory, and staff.')
            with st.form('admin_account_login'):
                admin_username = st.text_input('Admin username or email', key='admin_login_username')
                admin_password = st.text_input('Admin password', type='password', key='admin_login_password')
                if st.form_submit_button('Sign in as Administrator', type='primary'):
                    try:
                        session = web_client.request_api('POST', '/auth/admin-login', json={'username': admin_username, 'password': admin_password})
                    except APIError as error:
                        if 'Email not verified' in str(error):
                            st.session_state['pending_verification_email'] = admin_username.strip()
                            st.session_state['verification_step'] = 'enter_code'
                            st.session_state['account_page'] = 'verify'
                            st.session_state['account_notice'] = 'Please verify your email before signing in. Enter the verification code sent to your email.'
                            st.rerun()
                        else:
                            st.error(str(error))
                    else:
                        st.session_state['account_session'] = session
                        st.session_state.pop('staff_auth', None)
                        st.session_state.pop('staff_expires', None)
                        st.session_state['account_notice'] = f"Welcome back, {session['user']['name']}! Administrator controls loaded."
                        st.rerun()

            col_admin_pw, col_admin_vf = st.columns(2)
            with col_admin_pw:
                if st.button('Forgot password?', type='tertiary', key='admin_forgot_pwd'):
                    st.session_state['account_page'] = 'forgot_password'
                    st.rerun()
            with col_admin_vf:
                if st.button('Need to verify your email?', type='tertiary', key='admin_verify_email'):
                    st.session_state['account_page'] = 'verify'
                    st.rerun()

            st.markdown('---')
            st.caption('**Administrator Registration & Invitations**')
            st.info('Administrator accounts require an invitation token from an existing administrator, or server environment credentials.')
            with st.expander('Have an administrator invitation link or token?'):
                invite_token_input = st.text_input('Invitation token', key='manual_admin_invite_token', help='Paste the token from an existing administrator')
                if st.button('Proceed with Invitation Token', key='btn_submit_invite_token'):
                    if not invite_token_input.strip():
                        st.error('Please enter an invitation token.')
                    else:
                        st.session_state['admin_invite_token'] = invite_token_input.strip()[:128]
                        st.rerun()


def show_registration():
    st.caption('Create an account to save your order history.')
    if st.button('Already have an account? Sign in', type='tertiary'):
        st.session_state['account_page'] = True
        st.rerun()
    st.caption('Username: 3–40 letters/numbers/dots/hyphens. Password: 8–128 characters with upper, lower, digit and special char.')
    with st.form('register_customer'):
        username = st.text_input('Choose a username')
        email = st.text_input('Email address')
        name = st.text_input('First name')
        surname = st.text_input('Surname')
        phone_number = st.text_input('Phone number')
        password = st.text_input('Choose a password', type='password', help='At least 8 characters with upper, lower, number, special char.')
        confirm = st.text_input('Confirm password', type='password')
        if st.form_submit_button('Create account'):
            if valid_registration(username, password, confirm, name, surname, email, phone_number):
                try:
                    res = web_client.request_api('POST', '/auth/register', json={
                        'username': username, 'password': password,
                        'name': name.strip(), 'surname': surname.strip(),
                        'email': email.strip(), 'phone_number': phone_number.strip()
                    })
                except APIError as error:
                    st.error(str(error))
                else:
                    st.session_state['pending_verification_email'] = email.strip()
                    st.session_state['verification_step'] = 'enter_code'
                    st.session_state['account_page'] = 'verify'
                    st.session_state['account_notice'] = 'Account created! A verification code has been sent to your email. Enter it below to verify your account.'
                    st.rerun()


def show_email_status():
    st.subheader('Email delivery')
    try:
        status = web_client.request_api('GET', '/admin/email-status', headers=account_headers())
    except APIError as error:
        st.error(str(error))
        return
    if status.get('port_error'):
        st.warning(f"Email delivery is misconfigured: {status['port_error']}")
        return
    if not status.get('configured'):
        missing = ', '.join(status.get('missing') or [])
        st.warning(f'Email delivery (SMTP) is not configured (missing: {missing}). Verification and password-reset emails will not be sent until these are set.')
        return
    mode = 'SSL' if status.get('use_ssl') else 'STARTTLS'
    st.success(f"Email delivery (SMTP) is configured on port {status.get('port')} ({mode}).")
    if st.button('Send test email to me', key='send_admin_test_email'):
        try:
            result = web_client.request_api('POST', '/admin/test-email', headers=account_headers())
        except APIError as error:
            st.error(str(error))
        else:
            if result.get('sent'):
                st.success('Test email sent to your admin email address.')
            else:
                st.error(f"Test email failed ({result.get('error') or 'unknown error'}). Check your SMTP settings and server logs.")


def show_admin():
    with st.expander('Administrator controls', expanded=True):
        show_invitations()
        show_email_status()
        try:
            users = web_client.request_api('GET', '/admin/users', headers=account_headers())
            menu = web_client.request_api('GET', '/menu')
        except APIError as error:
            st.error(str(error))
            return
        st.subheader('Accounts')
        st.dataframe([{
            'Name': f"{user.get('name', '')} {user.get('surname', '')}".strip() or '—',
            'Username': user['username'],
            'Email': user.get('email', '') or '—',
            'Phone': user.get('phone_number', '') or '—',
            'Role': user['role'].title(),
            'Verified': 'Yes' if user.get('email_verified') else 'No',
            'Access': 'Active' if user['active'] else 'Disabled'
        } for user in users], hide_index=True)
        with st.form('create_staff', clear_on_submit=True):
            st.caption('Create a new staff account.')
            name = st.text_input('First name', key='staff_name')
            surname = st.text_input('Surname', key='staff_surname')
            email = st.text_input('Email address', key='staff_email')
            phone_number = st.text_input('Phone number', key='staff_phone')
            username = st.text_input('New staff username', key='staff_username')
            password = st.text_input('Temporary staff password', type='password', help='At least 8 chars with upper, lower, digit and special char.')
            confirm = st.text_input('Confirm staff password', type='password')
            if st.form_submit_button('Create staff account'):
                if valid_registration(username, password, confirm, name, surname, email, phone_number):
                    try:
                        res = web_client.request_api('POST', '/admin/staff', headers=account_headers(), json={
                            'username': username, 'password': password,
                            'name': name.strip(), 'surname': surname.strip(),
                            'email': email.strip(), 'phone_number': phone_number.strip()
                        })
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state['account_notice'] = 'Staff account created! A verification code has been sent to their email.'
                        st.rerun()

        for user in users:
            if not user.get('email_verified'):
                if st.button(f"Verify email for {user['username']}", key=f"verify-email-{user['id']}"):
                    try:
                        web_client.request_api('PATCH', f"/admin/users/{user['id']}", headers=account_headers(), json={'email_verified': True})
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state['account_notice'] = f"Email verified for {user['username']}."
                        st.rerun()
            if user['role'] == 'admin':
                continue
            action = 'Disable' if user['active'] else 'Enable'
            col1, col2 = st.columns(2)
            with col1:
                if st.button(f"{action} {user['username']}", key=f"access-{user['id']}"):
                    try:
                        web_client.request_api('PATCH', f"/admin/users/{user['id']}", headers=account_headers(), json={'active': not bool(user['active'])})
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.rerun()
            with col2:
                if st.button(f"Delete {user['username']}", key=f"delete-{user['id']}"):
                    try:
                        web_client.request_api('DELETE', f"/admin/users/{user['id']}", headers=account_headers())
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state['account_notice'] = f"Account {user['username']} deleted."
                        st.rerun()
        st.subheader('Stock')
        by_id = {item['id']: item for item in menu}
        if not by_id:
            st.info('No menu items are available to manage.')
            return
        item_id = st.selectbox('Product to update', list(by_id), format_func=lambda value: by_id[value]['name'])
        with st.form(f'manage_stock_{item_id}'):
            quantity = st.number_input('New available stock', min_value=0, max_value=10000,
                                       value=by_id[item_id]['stock'], key=f'stock-{item_id}')
            st.caption('This replaces the available quantity for the selected product.')
            if st.form_submit_button('Update stock'):
                try:
                    web_client.request_api('PATCH', f'/admin/menu/{item_id}', headers=account_headers(), json={'stock': quantity})
                except APIError as error:
                    st.error(str(error))
                else:
                    st.session_state['account_notice'] = 'Stock updated.'
                    st.rerun()


def show_invitations():
    st.subheader('Invite an administrator')
    st.caption('Anyone with this link can create an administrator account. Share it privately with your intended recipient. It expires after 24 hours and works once.')
    if st.button('Create admin invitation'):
        try:
            st.session_state['created_invitation'] = web_client.request_api('POST', '/admin/invitations', headers=account_headers())
        except APIError as error:
            st.error(str(error))
    created = st.session_state.get('created_invitation')
    try:
        invitations = web_client.request_api('GET', '/admin/invitations', headers=account_headers())
    except APIError as error:
        st.error(str(error))
        return
    if created and not any(i['id'] == created['id'] and not i['used_at'] and not i['revoked'] and i['expires_at'] > time.time() for i in invitations):
        st.session_state.pop('created_invitation', None)
        created = None
    if created:
        raw_base = os.environ.get('TAKEAWAY_WEBSITE_URL', '').strip()
        invite_query = '?' + urlencode({'admin_invite': created['token']})
        if raw_base:
            base = raw_base.rstrip('/') + '/'
            st.code(base + invite_query, language=None)
            st.caption('Copy this link now. It is not recoverable after you sign out.')
        else:
            st.code(invite_query, language=None)
            st.caption('Copy this invitation query now, or set TAKEAWAY_WEBSITE_URL to generate a full link. It is not recoverable after you sign out.')
    for invitation in invitations:
        if invitation['used_at'] or invitation['revoked'] or invitation['expires_at'] <= time.time():
            continue
        expires = datetime.fromtimestamp(invitation['expires_at'], timezone.utc).strftime('%d %b %Y %H:%M UTC')
        st.caption(f"Invitation #{invitation['id']} · expires {expires}")
        if st.button(f"Revoke invitation #{invitation['id']}"):
            try:
                web_client.request_api('DELETE', f"/admin/invitations/{invitation['id']}", headers=account_headers())
            except APIError as error:
                st.error(str(error))
            else:
                if created and created['id'] == invitation['id']:
                    st.session_state.pop('created_invitation', None)
                st.rerun()


def show_invitation_registration():
    st.title('Create your administrator account')
    st.caption('Use the invitation link and admin passcode to create your administrator sign-in. Username: 3–40 letters/numbers/dots/hyphens. Password: 8–128 characters with upper, lower, digit and special char.')
    if st.session_state.get('account_session'):
        st.info('You are already signed in. Sign out below to create a separate administrator account. Your invitation will stay open.')
        if st.button('Sign out and continue with invitation'):
            try:
                web_client.request_api('POST', '/auth/logout', headers=account_headers())
            except APIError as error:
                st.error(str(error))
            else:
                token = st.session_state['admin_invite_token']
                clear_account()
                st.session_state['admin_invite_token'] = token
                st.rerun()
    else:
        with st.form('accept_admin_invitation'):
            name = st.text_input('First name')
            surname = st.text_input('Surname')
            email = st.text_input('Email address')
            phone_number = st.text_input('Phone number')
            username = st.text_input('Admin username')
            admin_passcode = st.text_input('Admin passcode', type='password')
            password = st.text_input('Admin password', type='password')
            confirm = st.text_input('Confirm admin password', type='password')
            if st.form_submit_button('Create administrator account'):
                if not admin_passcode.strip():
                    st.error('Please enter the admin passcode.')
                elif valid_registration(username, password, confirm, name, surname, email, phone_number):
                    try:
                        res = web_client.request_api('POST', '/auth/accept-invitation', json={
                            'username': username, 'password': password,
                            'name': name.strip(), 'surname': surname.strip(),
                            'email': email.strip(), 'phone_number': phone_number.strip(),
                            'admin_passcode': admin_passcode.strip(),
                            'token': st.session_state['admin_invite_token']})
                    except APIError as error:
                        st.error(str(error))
                    else:
                        st.session_state.pop('admin_invite_token', None)
                        st.session_state['pending_verification_email'] = email.strip()
                        st.session_state['verification_step'] = 'enter_code'
                        st.session_state['account_page'] = 'verify'
                        st.session_state['account_notice'] = 'Administrator account created! A verification code has been sent to your email. Enter it below to verify your account.'
                        st.rerun()
    if st.button('Return to sign in', type='tertiary'):
        st.session_state.pop('admin_invite_token', None)
        st.session_state['account_page'] = True
        st.rerun()
