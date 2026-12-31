# Stage 8: publish a public demo

No public Render deployment is currently configured. Use the instructions below if you deploy BiteBox to another Python hosting provider.

`TAKEAWAY_API_URL` connects the website to the API; `TAKEAWAY_TEMPORARY_DEMO=1` runs the API in-process inside the website and displays the shared temporary-data notice. Existing local data is not uploaded automatically.

The website and API need running Python servers. GitHub Pages only serves static files and cannot run these servers. The public website link belongs in the README after it has been deployed and checked.

## Two services, one visitor link

- Website: Streamlit runs website.py and presents the public interface.
- API: Uvicorn runs api:app and stores accepted orders in SQLite.
- TAKEAWAY_API_URL: an environment variable on the website tells it where the hosted API lives. localhost on a hosting server means that server, not your home computer.
- TAKEAWAY_DATABASE_PATH: optionally points the API at a database on persistent storage. When omitted, it uses restaurant.db beside database.py, as before.

## Staff login and private tracking

Set `TAKEAWAY_STAFF_USERNAME` and `TAKEAWAY_STAFF_PASSWORD` in the hosting service's secret environment settings. Choose a unique, randomly generated password of at least 16 characters. There is no default account: missing credentials or a shorter password keep staff routes locked. Never commit these values.

For the two-service setup, configure credentials on the **API**. When `TAKEAWAY_TEMPORARY_DEMO=1`, the website runs its API in-process, so configure credentials on the **website service** instead (and on any separately accessible API you still run). Restart the relevant service after changing secrets. Use HTTPS for both public services because staff authentication uses HTTP Basic over the server-to-server connection.

The legacy shared staff login remains available through the Staff tab. Credentials stay in that Streamlit session's server memory, with a one-hour UI login limit and explicit logout. Individual staff accounts are also available through the account controls described below.

## Customer and administrator accounts

### Invite another administrator

Sign in as an existing administrator, open **Your account → Administrator controls**, and select **Create admin invitation**. Copy the displayed link and share it privately with the intended administrator. The recipient opens the link, chooses their own username/password, and then signs in normally. Public registration remains customer-only.

Invitations expire after 24 hours and can be accepted once. Administrators can revoke pending invitations from the same screen. An unavailable username does not consume an invitation. The API stores only a hash of the token and atomically creates the account and consumes the invitation. Anyone holding an unused link can claim its admin access; share it only with the intended recipient. Do not post links publicly. The website removes the token from its visible URL after loading, but the initial URL may still exist in browser history or hosting logs.

`TAKEAWAY_WEBSITE_URL` on the website service (and API service if sending password-reset emails) controls the full link destination. It is blank by default, which displays relative `?admin_invite=...` and `?reset_token=...` queries; set it to your website address for a deployment or `http://localhost:8501` for local testing. Invitations belong to the API/database that issued them. Temporary demo storage resets invalidate invitations and remove created accounts. The first administrator still requires the bootstrap settings below.

Customers use **Customer Sign In** at the top of the storefront to open the sign-in and registration page. Individual staff accounts use the **Staff Sign In** tab, and administrators select **Admin Sign In** (or **Admin portal** in the footer). After registering or signing in, the **🍔 BiteBox** logo returns to the storefront with the trolley preserved. Signed-in visitors can reopen the page through **Your account**. Usernames contain 3–40 letters, numbers, dots, hyphens or underscores; passwords contain 8–128 characters with at least one uppercase letter, lowercase letter, digit, and special character. Signed-in users can view their own order history, change their password, delete their account, and sign out. Guest checkout and private tracking codes remain available. Guest orders are not automatically transferred to an account.

Before the first startup with accounts enabled, set these secret environment variables on the service running the API:

- `TAKEAWAY_ADMIN_USERNAME`: your chosen administrator username.
- `TAKEAWAY_ADMIN_PASSWORD`: a unique password of 16–128 characters.
- `TAKEAWAY_ADMIN_PASSCODE`: a secret passcode required to accept administrator invitations (fails closed with HTTP 403 if unset).
- `SMTP_HOST`, `SMTP_PORT` (default `587` STARTTLS; `465` uses SSL), `SMTP_USER`, `SMTP_PASS`, `SMTP_FROM` (optional verified sender; defaults to `SMTP_USER`): SMTP credentials for sending email verification codes and password-reset links. Administrators can verify configuration and send a test email inside **Administrator controls → Email delivery**. For local development only, `TAKEAWAY_DEV_LOG_EMAILS=1` logs outgoing emails to stdout when SMTP is not configured.

For embedded demo mode (`TAKEAWAY_TEMPORARY_DEMO=1`), set them on the website service. For a separate API, set them on the API service. Deploy the updated website and API together. There is no default admin password or passcode, and public registration always creates a customer.

Sign in through **Admin Sign In** using the administrator credentials. **Administrator controls** provides account access management, individual staff account creation and menu stock updates. The **Staff** tab provides kitchen order status controls for both staff and administrators.

| Role | Controls |
| --- | --- |
| Customer | Checkout, own order history, password change, account deletion, sign out |
| Staff | Customer controls plus kitchen orders and queue |
| Administrator | Staff controls plus create staff, enable/disable/delete non-admin accounts, invite admins, replace product stock |

The initial administrator is created once. Restarts do not overwrite its password or create more administrators; use the signed-in password-change form or the **Forgot password?** email reset flow to update the password. The admin account cannot be disabled through account management controls, and the sole remaining administrator cannot be deleted.

Passwords are salted and hashed with PBKDF2-SHA256. Verification codes, reset tokens, invitation tokens, session tokens, and tracking codes are stored as SHA-256 hashes. Login, verification, and password-reset attempts are rate limited, and responses avoid confirming whether an account exists. Login sessions expire after one hour; signing out revokes that session, and changing or resetting a password or disabling an account revokes all its sessions. Permissions and order ownership are checked by the API, not just by hiding buttons.

Accounts and order history use the same SQLite database. `TAKEAWAY_DATABASE_PATH` selects its location; the parent directory must already exist and be writable. Use persistent storage to retain accounts across hosting restarts. The temporary public demo can lose accounts as well as orders when its storage resets.

Checkout returns a private random tracking code. Customers see only orders whose codes they hold, can save a code and enter it in a new session, and can remove an order from their session with Forget order. Codes are bearer secrets: anyone holding one can read that order. Only SHA-256 hashes are stored in SQLite; codes are sent in POST bodies, never URL query strings. Order responses use `Cache-Control: no-store`. Lost codes cannot be recovered; orders from before this update remain visible to staff only. Demo resets also remove tracked orders.

`GET /orders`, `GET /queue`, `GET /staff/session`, and `PATCH /orders/{id}/status` require staff authentication. `POST /orders`, `POST /checkout`, `GET /menu`, and `POST /track` remain public; `/track` requires the private code. In API docs, use Authorize to supply staff credentials when testing protected routes.

## Storage

A free disposable demo can recreate its fictional database after server restarts. It must say clearly that data is temporary. A persistent version needs durable database storage; check your hosting provider's pricing and do not create paid resources without reviewing and accepting the cost.

Existing local restaurant.db is never uploaded. The public demo begins with fictional initial stock. All visitors would share this demo inventory unless a later stage adds separate visitor sessions.

## Free Streamlit Community Cloud setup

This is the recommended free deployment for BiteBox. The current live demo is [bitebox-gl3acm66y5rgvztbmxrvm9.streamlit.app](https://bitebox-gl3acm66y5rgvztbmxrvm9.streamlit.app/). Streamlit Community Cloud can run `website.py` directly from the public GitHub repository. Enable embedded demo mode so the Streamlit process runs the FastAPI routes in-process; this avoids needing a second hosted API service.

1. Sign in to Streamlit Community Cloud with the GitHub account that owns this repository.
2. Choose **Create app**, select `KarlWendi/BiteBox`, branch `main`, and set the entrypoint to `website.py`.
3. After the first deploy, open the app's **Settings → Secrets** panel and add secrets in TOML format. Use your own private values; never commit them to GitHub:

```toml
TAKEAWAY_TEMPORARY_DEMO = "1"
TAKEAWAY_WEBSITE_URL = "https://YOUR_APP_NAME.streamlit.app"
TAKEAWAY_ADMIN_USERNAME = "your-admin-name"
TAKEAWAY_ADMIN_PASSWORD = "your-unique-admin-password"
TAKEAWAY_ADMIN_PASSCODE = "your-private-invitation-passcode"
```

The administrator password must be 16–128 characters. Add `SMTP_HOST`, `SMTP_PORT`, `SMTP_USER` and `SMTP_PASS` only when you have a permitted SMTP account and want real verification and password-reset emails. Without SMTP, the demo still runs, but email delivery is not available.

4. Save the secrets and reboot the app. Streamlit provides the public `https://...streamlit.app` address; test the menu, a fictional checkout, customer/admin sign-in and order tracking before sharing it.

The embedded demo uses temporary shared SQLite data. Orders, accounts and invitations can disappear when the app restarts, so this free deployment is for demonstration rather than production use. The website copies these known secrets into the environment expected by the existing API boundary, so local two-process development remains unchanged.

## Generic hosting setup

Create two Python web services from this GitHub repository. For both, use the build command `pip install -r requirements.txt` and a supported Python version matching the tested workflow.

API start command:

```text
uvicorn api:app --host 0.0.0.0 --port $PORT
```

Set the API health-check path to `/health` (checks SQLite connectivity and returns `503` if unavailable; `/` also remains available). Once the API is running, copy its HTTPS service address.

For local development, copy `.env.example` to `.env`, fill in your own secrets, and run `python start_website.py` (it automatically detects a local `.venv` and loads `.env`).

Website start command:

```text
streamlit run website.py --server.address 0.0.0.0 --server.port $PORT --server.headless true --browser.gatherUsageStats false
```

Set `TAKEAWAY_API_URL` on the website to the API's HTTPS address, without a trailing slash, and set `TAKEAWAY_WEBSITE_URL` to the website's public HTTPS address for full invite and password-reset links. Set the website health-check path to `/_stcore/health`. Do not enter the local 127.0.0.1 address. Keep Streamlit's default browser security protections enabled.

For durable SQLite, attach a persistent disk to the API only and point `TAKEAWAY_DATABASE_PATH` at a file under its mount path, such as `/var/data/restaurant.db`. Keep a single API instance with this SQLite database.

## Before adding the live link

Open the website's public HTTPS address in a separate browser session. Confirm the menu loads, submit one fictional order, check the confirmation and stock, then refresh and change station counts without creating another order. Check unavailable stock rejection. Verify restart behaviour agrees with the chosen storage model. Only then add a `Try the live demo` link to README.md and the GitHub repository's Website field.

Signing up, authorising GitHub access and accepting hosting costs require the account owner. No public URL is available until the provider has successfully deployed both services.
