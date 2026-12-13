# SMART HOST

Premium-light FastAPI control panel for a Python and Node.js bot-hosting platform.

## Current implemented features
- Responsive dashboard and SMART branding.
- GitHub OAuth authorization with one-time state validation.
- Encrypted GitHub access-token storage using Fernet.
- Authenticated repository listing (up to 100 recently updated repositories).
- Authenticated project selection: verifies repository access with GitHub and stores selected projects in SQLite.
- Disconnect/revoke locally stored GitHub token.
- Railway OAuth connection for each user's own Railway account, with CSRF state validation and encrypted access/refresh-token storage.
- Automatic Railway access-token refresh and listing of the workspaces explicitly shared by the user.
- Health endpoint reports whether OAuth configuration is present.

## Railway configuration

Create a GitHub OAuth App at https://github.com/settings/developers. Set its callback URL exactly to:

`https://smart-host-production.up.railway.app/auth/github/callback`

Add a Railway Volume mounted at `/data`, then set `SMART_HOST_DB=/data/smart_host.sqlite3` so encrypted account tokens survive restarts and redeploys. The app creates the database directory if it does not already exist. Without this setting, it falls back to temporary `/tmp` storage and account connections can be lost after a restart. Add these Railway service variables (never commit real values):

- `APP_URL=https://smart-host-production.up.railway.app`
- `APP_SECRET_KEY`: long random secret (32+ random bytes). Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `GITHUB_CLIENT_ID`: OAuth App client ID.
- `GITHUB_CLIENT_SECRET`: OAuth App client secret.
- `TOKEN_ENCRYPTION_KEY`: Fernet key generated with Python:
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- `COOKIE_SECURE=true`
- `RAILWAY_CLIENT_ID`: Client ID from your Railway OAuth App.
- `RAILWAY_CLIENT_SECRET`: Client Secret from your Railway OAuth App.

Redeploy after setting variables. OAuth callback URL must match exactly. The GitHub OAuth scope is `read:user repo`, which grants access to repositories the authorizing account can access.

Create a Railway OAuth App in your Railway workspace settings → Developer → New OAuth App. Set this exact callback URL:

`https://smart-host-production.up.railway.app/auth/railway/callback`

SMART HOST requests `openid email profile offline_access workspace:member`. Each user authorizes their own Railway account and chooses the workspace(s) to share. Their Railway usage is billed to their own Railway account. Do not ask users to paste Railway API tokens into SMART HOST.

## Local development
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Important production limitations
**Railway account linking is not yet deployment.** This version connects each user's Railway account, refreshes tokens, and lists authorized workspaces. It does not yet create Railway projects/services, trigger deployments, manage bot processes, or stream logs. Before enabling public deployments, build a separate worker service with rootless isolated containers, strict CPU/RAM/PID/disk/time limits, network egress policy, job queue, persistent database, per-user authentication/quotas, encrypted environment secrets, audit logs, abuse reporting, and an operator kill switch. Never expose the web process or Docker socket as an arbitrary-code runner.
