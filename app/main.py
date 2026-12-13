import os
import sqlite3
from pathlib import Path
from urllib.parse import urlencode

import httpx
from cryptography.fernet import Fernet, InvalidToken
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from starlette.middleware.sessions import SessionMiddleware

BASE_DIR = Path(__file__).resolve().parent
DB_PATH = Path(os.getenv("SMART_HOST_DB", "/tmp/smart_host.sqlite3"))
CLIENT_ID = os.getenv("GITHUB_CLIENT_ID", "").strip()
CLIENT_SECRET = os.getenv("GITHUB_CLIENT_SECRET", "").strip()
APP_SECRET = os.getenv("APP_SECRET_KEY", "")
TOKEN_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")
APP_URL = os.getenv("APP_URL", "").rstrip("/")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"

app = FastAPI(title="SMART HOST", version="0.2.0", description="SMART HOST control plane")
app.add_middleware(
    SessionMiddleware,
    secret_key=APP_SECRET or "unsafe-development-secret-change-me",
    session_cookie="smart_host_session",
    same_site="lax",
    https_only=COOKIE_SECURE,
    max_age=60 * 60 * 12,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS github_tokens (
            github_id INTEGER PRIMARY KEY,
            login TEXT NOT NULL,
            encrypted_token BLOB NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS projects (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            github_id INTEGER NOT NULL,
            repo_id INTEGER NOT NULL,
            full_name TEXT NOT NULL,
            default_branch TEXT NOT NULL,
            language TEXT NOT NULL DEFAULT 'Unknown',
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
            UNIQUE(github_id, repo_id)
        )""")


def get_fernet():
    if not TOKEN_KEY:
        raise HTTPException(503, "TOKEN_ENCRYPTION_KEY is not configured")
    try:
        return Fernet(TOKEN_KEY.encode())
    except Exception as exc:
        raise HTTPException(503, "TOKEN_ENCRYPTION_KEY must be a valid Fernet key") from exc


def config_ready():
    return bool(CLIENT_ID and CLIENT_SECRET and APP_SECRET and TOKEN_KEY and APP_URL)


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "SMART HOST",
        "version": app.version,
        "github_oauth_configured": config_ready(),
    }


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "title": "SMART HOST",
            "github_configured": config_ready(),
            "github_user": request.session.get("github_user"),
        },
    )


@app.get("/auth/github")
async def github_login(request: Request):
    if not config_ready():
        raise HTTPException(
            503,
            "GitHub OAuth is not configured. Set GITHUB_CLIENT_ID, GITHUB_CLIENT_SECRET, APP_SECRET_KEY, TOKEN_ENCRYPTION_KEY and APP_URL.",
        )
    import secrets
    state = secrets.token_urlsafe(32)
    request.session["oauth_state"] = state
    params = {
        "client_id": CLIENT_ID,
        "redirect_uri": f"{APP_URL}/auth/github/callback",
        "scope": "read:user repo",
        "state": state,
    }
    return RedirectResponse("https://github.com/login/oauth/authorize?" + urlencode(params))


@app.get("/auth/github/callback")
async def github_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    expected = request.session.pop("oauth_state", None)
    if error:
        raise HTTPException(400, "GitHub authorization was cancelled or denied")
    if not code or not expected or not state or not secrets_compare(state, expected):
        raise HTTPException(400, "Invalid OAuth state. Please connect GitHub again.")
    if not config_ready():
        raise HTTPException(503, "GitHub OAuth configuration is incomplete")
    async with httpx.AsyncClient(timeout=20) as client:
        token_response = await client.post(
            "https://github.com/login/oauth/access_token",
            headers={"Accept": "application/json"},
            data={
                "client_id": CLIENT_ID,
                "client_secret": CLIENT_SECRET,
                "code": code,
                "redirect_uri": f"{APP_URL}/auth/github/callback",
            },
        )
        if token_response.status_code != 200:
            raise HTTPException(502, "GitHub token exchange failed")
        try:
            token_data = token_response.json()
        except ValueError:
            raise HTTPException(502, "GitHub returned an unreadable token response")

        access_token = token_data.get("access_token")
        if not access_token:
            # GitHub returns safe OAuth error fields such as
            # incorrect_client_credentials, bad_verification_code, or
            # redirect_uri_mismatch. Show these, but never expose credentials.
            oauth_error = str(token_data.get("error") or "unknown_error")[:100]
            oauth_description = str(
                token_data.get("error_description") or "No explanation was provided by GitHub."
            )[:240]
            raise HTTPException(
                400,
                f"GitHub OAuth failed ({oauth_error}): {oauth_description}. "
                "Check that the Client ID and Client Secret belong to the same OAuth App "
                "and that its callback URL exactly matches APP_URL + /auth/github/callback.",
            )
        headers = {"Authorization": f"Bearer {access_token}", "Accept": "application/vnd.github+json"}
        user_response = await client.get("https://api.github.com/user", headers=headers)
        if user_response.status_code != 200:
            raise HTTPException(502, "Could not verify GitHub account")
        user = user_response.json()
    encrypted = get_fernet().encrypt(access_token.encode())
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT INTO github_tokens(github_id, login, encrypted_token) VALUES(?,?,?) "
            "ON CONFLICT(github_id) DO UPDATE SET login=excluded.login, encrypted_token=excluded.encrypted_token, updated_at=CURRENT_TIMESTAMP",
            (int(user["id"]), user["login"], encrypted),
        )
    request.session.clear()
    request.session["github_user"] = {"id": int(user["id"]), "login": user["login"], "avatar_url": user.get("avatar_url", "")}
    return RedirectResponse("/", status_code=303)


def secrets_compare(a: str, b: str) -> bool:
    import hmac
    return hmac.compare_digest(a, b)


def load_token(github_id: int) -> str:
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute("SELECT encrypted_token FROM github_tokens WHERE github_id=?", (github_id,)).fetchone()
    if not row:
        raise HTTPException(401, "Connect your GitHub account first")
    try:
        return get_fernet().decrypt(row[0]).decode()
    except (InvalidToken, ValueError):
        raise HTTPException(503, "Stored GitHub token cannot be decrypted; reconnect GitHub")


@app.get("/api/repos")
async def list_repositories(request: Request):
    user = request.session.get("github_user")
    if not user:
        raise HTTPException(401, "Connect GitHub first")
    token = load_token(int(user["id"]))
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            "https://api.github.com/user/repos",
            headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
            params={"sort": "updated", "per_page": 100, "affiliation": "owner,collaborator,organization_member"},
        )
    if response.status_code == 401:
        raise HTTPException(401, "GitHub authorization expired; reconnect GitHub")
    if response.status_code != 200:
        raise HTTPException(502, "GitHub repository list is temporarily unavailable")
    repos = [
        {
            "id": repo["id"],
            "full_name": repo["full_name"],
            "name": repo["name"],
            "private": repo["private"],
            "default_branch": repo["default_branch"],
            "html_url": repo["html_url"],
            "language": repo.get("language") or "Unknown",
            "updated_at": repo["updated_at"],
        }
        for repo in response.json()
    ]
    return {"repositories": repos, "count": len(repos)}


@app.get("/api/projects")
async def list_projects(request: Request):
    user = request.session.get("github_user")
    if not user:
        raise HTTPException(401, "Connect GitHub first")
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            "SELECT id, repo_id, full_name, default_branch, language, created_at "
            "FROM projects WHERE github_id=? ORDER BY id DESC",
            (int(user["id"]),),
        ).fetchall()
    return {"projects": [
        {"id": row[0], "repo_id": row[1], "full_name": row[2],
         "default_branch": row[3], "language": row[4], "created_at": row[5]}
        for row in rows
    ], "count": len(rows)}


@app.post("/api/projects/select")
async def select_project(request: Request):
    user = request.session.get("github_user")
    if not user:
        raise HTTPException(401, "Connect GitHub first")
    try:
        payload = await request.json()
        repo_id = int(payload.get("repo_id", 0))
    except (ValueError, TypeError):
        raise HTTPException(400, "A valid repo_id is required")
    if repo_id <= 0:
        raise HTTPException(400, "A valid repo_id is required")
    token = load_token(int(user["id"]))
    headers = {"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"}
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.get(
            "https://api.github.com/repositories/" + str(repo_id), headers=headers
        )
    if response.status_code == 404:
        raise HTTPException(404, "Repository not found or not accessible")
    if response.status_code == 401:
        raise HTTPException(401, "GitHub authorization expired; reconnect GitHub")
    if response.status_code != 200:
        raise HTTPException(502, "Could not verify repository with GitHub")
    repo = response.json()
    if int(repo.get("owner", {}).get("id", -1)) != int(user["id"]) and not repo.get("permissions", {}).get("push", False):
        raise HTTPException(403, "You need write access to select this repository")
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            "INSERT INTO projects(github_id, repo_id, full_name, default_branch, language) "
            "VALUES(?,?,?,?,?) ON CONFLICT(github_id, repo_id) DO UPDATE SET "
            "full_name=excluded.full_name, default_branch=excluded.default_branch, language=excluded.language",
            (int(user["id"]), repo_id, repo["full_name"], repo["default_branch"], repo.get("language") or "Unknown"),
        )
    return {"status": "saved", "project": {
        "repo_id": repo_id, "full_name": repo["full_name"],
        "default_branch": repo["default_branch"], "language": repo.get("language") or "Unknown",
    }}


@app.post("/auth/logout")
async def github_logout(request: Request):
    user = request.session.get("github_user")
    if user:
        with sqlite3.connect(DB_PATH) as db:
            db.execute("DELETE FROM github_tokens WHERE github_id=?", (int(user["id"]),))
    request.session.clear()
    return RedirectResponse("/", status_code=303)
