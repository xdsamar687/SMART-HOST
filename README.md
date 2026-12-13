# SMART HOST

Premium-light FastAPI control panel for a Python and Node.js bot-hosting platform.

## Current implemented features
- Responsive dashboard and SMART branding.
- GitHub OAuth authorization with one-time state validation.
- Encrypted GitHub access-token storage using Fernet.
- Authenticated repository listing (up to 100 recently updated repositories).
- Authenticated project selection: verifies repository access with GitHub and stores selected projects in SQLite.
- Disconnect/revoke local stored GitHub token.
- Health endpoint reports whether OAuth configuration is present.

## Railway configuration

Create a GitHub OAuth App at https://github.com/settings/developers. Set its callback URL exactly to:

`https://smart-host-production.up.railway.app/auth/github/callback`

Add a Railway Volume mounted at `/data`, then set `SMART_HOST_DB=/data/smart_host.sqlite3` so encrypted account tokens survive restarts and redeploys. Add these Railway service variables (never commit real values):

- `APP_URL=https://smart-host-production.up.railway.app`
- `APP_SECRET_KEY`: long random secret (32+ random bytes). Generate with `python -c "import secrets; print(secrets.token_urlsafe(48))"`.
- `GITHUB_CLIENT_ID`: OAuth App client ID.
- `GITHUB_CLIENT_SECRET`: OAuth App client secret.
- `TOKEN_ENCRYPTION_KEY`: Fernet key generated with Python:
  ```bash
  python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
  ```
- `COOKIE_SECURE=true`

Redeploy after setting variables. OAuth callback URL must match exactly. The GitHub OAuth scope is `read:user repo`, which grants access to repositories the authorizing account can access.

## Local development
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```

## Important production limitations
**Project selection is not bot deployment.** This version can connect GitHub, list repositories, and save selected projects, but it does not execute user code. Before enabling public deployments, build a separate worker service with rootless isolated containers, strict CPU/RAM/PID/disk/time limits, network egress policy, job queue, persistent database, per-user authentication/quotas, encrypted environment secrets, audit logs, abuse reporting, and an operator kill switch. Never expose the web process or Docker socket as an arbitrary-code runner.
