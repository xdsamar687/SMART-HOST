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
RAILWAY_CLIENT_ID = os.getenv("RAILWAY_CLIENT_ID", "").strip()
RAILWAY_CLIENT_SECRET = os.getenv("RAILWAY_CLIENT_SECRET", "").strip()
APP_SECRET = os.getenv("APP_SECRET_KEY", "")
TOKEN_KEY = os.getenv("TOKEN_ENCRYPTION_KEY", "")
APP_URL = os.getenv("APP_URL", "").rstrip("/")
COOKIE_SECURE = os.getenv("COOKIE_SECURE", "true").lower() == "true"

app = FastAPI(title="SMART HOST", version="0.2.0", description="SMART HOST control plane")
if not APP_SECRET:
    raise RuntimeError("APP_SECRET_KEY must be configured; refusing to start with an insecure fallback.")
if len(APP_SECRET) < 32:
    raise RuntimeError("APP_SECRET_KEY must contain at least 32 characters.")

app.add_middleware(
    SessionMiddleware,
    secret_key=APP_SECRET,
    session_cookie="smart_host_session",
    same_site="lax",
    https_only=COOKIE_SECURE,
    max_age=60 * 60 * 12,
)
app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
templates = Jinja2Templates(directory=BASE_DIR / "templates")


def init_db():
    # Ensure the configured database directory exists (for example, /data on a Railway Volume).
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(DB_PATH, timeout=20) as db:
        db.execute("""CREATE TABLE IF NOT EXISTS github_tokens (
            github_id INTEGER PRIMARY KEY,
            login TEXT NOT NULL,
            encrypted_token BLOB NOT NULL,
            updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        )""")
        db.execute("""CREATE TABLE IF NOT EXISTS railway_tokens (
            railway_sub TEXT PRIMARY KEY,
            email TEXT NOT NULL DEFAULT '',
            name TEXT NOT NULL DEFAULT '',
            picture TEXT NOT NULL DEFAULT '',
            encrypted_access_token BLOB NOT NULL,
            encrypted_refresh_token BLOB NOT NULL,
            expires_at INTEGER NOT NULL,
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


def github_config_ready():
    return bool(CLIENT_ID and CLIENT_SECRET and APP_SECRET and TOKEN_KEY and APP_URL)


def railway_config_ready():
    return bool(RAILWAY_CLIENT_ID and RAILWAY_CLIENT_SECRET and APP_SECRET and TOKEN_KEY and APP_URL)


def config_ready():
    return github_config_ready()


@app.on_event("startup")
async def startup():
    init_db()


@app.get("/health")
async def health():
    return {
        "status": "ok",
        "service": "SMART HOST",
        "version": app.version,
        "github_oauth_configured": github_config_ready(),
        "railway_oauth_configured": railway_config_ready(),
        "database_persistent_path_configured": str(DB_PATH) != "/tmp/smart_host.sqlite3",
    }


@app.get("/api/session")
async def api_session(request: Request):
    user = request.session.get("github_user")
    if not user:
        return {"github_connected": False}
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute(
            "SELECT encrypted_token FROM github_tokens WHERE github_id=?",
            (int(user["id"]),),
        ).fetchone()
    if not row:
        return {"github_connected": False}
    try:
        get_fernet().decrypt(row[0])
    except (InvalidToken, ValueError, HTTPException):
        return {"github_connected": False}
    return {"github_connected": True}


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request):
    return templates.TemplateResponse(
        request=request,
        name="dashboard.html",
        context={
            "title": "SMART HOST",
            "github_configured": github_config_ready(),
            "github_user": request.session.get("github_user"),
            "railway_configured": railway_config_ready(),
            "railway_user": request.session.get("railway_user"),
        },
    )


@app.get("/auth/github")
async def github_login(request: Request):
    if not github_config_ready():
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
    repos = []
    async with httpx.AsyncClient(timeout=20) as client:
        for page in range(1, 6):
            response = await client.get(
                "https://api.github.com/user/repos",
                headers={"Authorization": f"Bearer {token}", "Accept": "application/vnd.github+json"},
                params={
                    "sort": "updated",
                    "per_page": 100,
                    "page": page,
                    "affiliation": "owner,collaborator,organization_member",
                },
            )
            if response.status_code == 401:
                raise HTTPException(401, "GitHub authorization expired; reconnect GitHub")
            if response.status_code != 200:
                raise HTTPException(502, "GitHub repository list is temporarily unavailable")
            page_repos = response.json()
            repos.extend(page_repos)
            if len(page_repos) < 100:
                break
    result = [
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
        for repo in repos
    ]
    return {"repositories": result, "count": len(result)}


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



RAILWAY_AUTH_URL = "https://backboard.railway.com/oauth/auth"
RAILWAY_TOKEN_URL = "https://backboard.railway.com/oauth/token"
RAILWAY_ME_URL = "https://backboard.railway.com/oauth/me"
RAILWAY_API_URL = "https://backboard.railway.com/graphql/v2"

RAILWAY_API_TOKEN = os.getenv("RAILWAY_API_TOKEN", "").strip()


async def railway_api_token_graphql(query: str, variables: dict | None = None):
    if not RAILWAY_API_TOKEN:
        raise HTTPException(503, "RAILWAY_API_TOKEN is not configured")
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            RAILWAY_API_URL,
            headers={
                "Authorization": f"Bearer {RAILWAY_API_TOKEN}",
                "Content-Type": "application/json",
            },
            json={"query": query, "variables": variables or {}},
        )
    try:
        payload = response.json()
    except ValueError:
        raise HTTPException(502, "Railway API returned an unreadable response")
    if response.status_code != 200 or payload.get("errors"):
        errors = payload.get("errors") or []
        message = str(errors[0].get("message", "Railway API request failed"))[:200] if errors else "Railway API request failed"
        raise HTTPException(502, message)
    return payload.get("data") or {}


@app.get("/api/railway/token-status")
async def railway_api_token_status(request: Request):
    if not request.session.get("github_user"):
        raise HTTPException(401, "Connect GitHub first")
    data = await railway_api_token_graphql(
        "query { projects { edges { node { id name } } } }"
    )
    projects = [
        {"id": item["node"]["id"], "name": item["node"]["name"]}
        for item in (data.get("projects") or {}).get("edges", [])
        if item.get("node")
    ]
    return {"connected": True, "project_count": len(projects), "projects": projects}


def save_railway_tokens(railway_sub: str, profile: dict, token_data: dict):
    expires_in = max(60, int(token_data.get("expires_in", 3600)))
    access = get_fernet().encrypt(str(token_data["access_token"]).encode())
    refresh = get_fernet().encrypt(str(token_data["refresh_token"]).encode())
    with sqlite3.connect(DB_PATH) as db:
        db.execute(
            """INSERT INTO railway_tokens
            (railway_sub,email,name,picture,encrypted_access_token,encrypted_refresh_token,expires_at)
            VALUES(?,?,?,?,?,?,?)
            ON CONFLICT(railway_sub) DO UPDATE SET
            email=excluded.email,name=excluded.name,picture=excluded.picture,
            encrypted_access_token=excluded.encrypted_access_token,
            encrypted_refresh_token=excluded.encrypted_refresh_token,
            expires_at=excluded.expires_at,updated_at=CURRENT_TIMESTAMP""",
            (railway_sub, profile.get("email", ""), profile.get("name", ""),
             profile.get("picture", ""), access, refresh,
             int(__import__("time").time()) + expires_in),
        )


async def railway_refresh_token(railway_sub: str) -> str:
    import time
    with sqlite3.connect(DB_PATH) as db:
        row = db.execute(
            "SELECT encrypted_access_token,encrypted_refresh_token,expires_at FROM railway_tokens WHERE railway_sub=?",
            (railway_sub,),
        ).fetchone()
    if not row:
        raise HTTPException(401, "Connect your Railway account first")
    try:
        access = get_fernet().decrypt(row[0]).decode()
        refresh = get_fernet().decrypt(row[1]).decode()
    except (InvalidToken, ValueError):
        raise HTTPException(503, "Stored Railway credentials cannot be decrypted; reconnect Railway")
    if int(row[2]) > int(time.time()) + 90:
        return access
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            RAILWAY_TOKEN_URL,
            auth=(RAILWAY_CLIENT_ID, RAILWAY_CLIENT_SECRET),
            data={"grant_type": "refresh_token", "refresh_token": refresh},
        )
    if response.status_code != 200:
        raise HTTPException(401, "Railway authorization expired; reconnect Railway")
    try:
        data = response.json()
        if not data.get("access_token") or not data.get("refresh_token"):
            raise ValueError("missing token")
    except (ValueError, TypeError):
        raise HTTPException(502, "Railway returned an invalid refresh response")
    with sqlite3.connect(DB_PATH) as db:
        profile_row = db.execute(
            "SELECT email,name,picture FROM railway_tokens WHERE railway_sub=?", (railway_sub,)
        ).fetchone()
    profile = {"email": profile_row[0], "name": profile_row[1], "picture": profile_row[2]}
    save_railway_tokens(railway_sub, profile, data)
    return data["access_token"]


async def railway_graphql(railway_sub: str, query: str, variables: dict | None = None):
    token = await railway_refresh_token(railway_sub)
    async with httpx.AsyncClient(timeout=30) as client:
        response = await client.post(
            RAILWAY_API_URL,
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            json={"query": query, "variables": variables or {}},
        )
    if response.status_code == 401:
        raise HTTPException(401, "Railway authorization expired; reconnect Railway")
    try:
        payload = response.json()
    except ValueError:
        raise HTTPException(502, "Railway API returned an unreadable response")
    if response.status_code != 200 or payload.get("errors"):
        # Do not expose tokens or raw request headers in errors.
        errors = payload.get("errors") or []
        message = str(errors[0].get("message", "Railway API request failed"))[:240] if errors else "Railway API request failed"
        raise HTTPException(502, message)
    return payload.get("data") or {}


@app.get("/auth/railway")
async def railway_login(request: Request):
    if not railway_config_ready():
        raise HTTPException(503, "Set RAILWAY_CLIENT_ID and RAILWAY_CLIENT_SECRET in Railway Variables first.")
    import secrets
    state = secrets.token_urlsafe(32)
    request.session["railway_oauth_state"] = state
    params = {
        "response_type": "code",
        "client_id": RAILWAY_CLIENT_ID,
        "redirect_uri": f"{APP_URL}/auth/railway/callback",
        "scope": "openid email profile offline_access workspace:member",
        "state": state,
        "prompt": "consent",
    }
    return RedirectResponse(RAILWAY_AUTH_URL + "?" + urlencode(params))


@app.get("/auth/railway/callback")
async def railway_callback(request: Request, code: str = "", state: str = "", error: str = ""):
    expected = request.session.pop("railway_oauth_state", None)
    if error:
        raise HTTPException(400, "Railway authorization was cancelled or denied.")
    if not code or not expected or not state or not secrets_compare(state, expected):
        raise HTTPException(400, "Invalid Railway OAuth state. Connect Railway again.")
    if not railway_config_ready():
        raise HTTPException(503, "Railway OAuth configuration is incomplete.")
    redirect_uri = f"{APP_URL}/auth/railway/callback"
    async with httpx.AsyncClient(timeout=20) as client:
        response = await client.post(
            RAILWAY_TOKEN_URL,
            auth=(RAILWAY_CLIENT_ID, RAILWAY_CLIENT_SECRET),
            data={"grant_type": "authorization_code", "code": code, "redirect_uri": redirect_uri},
        )
        if response.status_code != 200:
            raise HTTPException(400, "Railway token exchange failed. Check OAuth credentials and callback URL.")
        try:
            token_data = response.json()
        except ValueError:
            raise HTTPException(502, "Railway returned an unreadable token response.")
        if not token_data.get("access_token") or not token_data.get("refresh_token"):
            raise HTTPException(502, "Railway did not return both access and refresh tokens. Reconnect with offline access.")
        profile_response = await client.get(
            RAILWAY_ME_URL, headers={"Authorization": f"Bearer {token_data['access_token']}"}
        )
        if profile_response.status_code != 200:
            raise HTTPException(502, "Could not verify the Railway account.")
        profile = profile_response.json()
    railway_sub = str(profile.get("sub") or "")
    if not railway_sub:
        raise HTTPException(502, "Railway profile did not include an account identifier.")
    save_railway_tokens(railway_sub, profile, token_data)
    request.session["railway_user"] = {
        "sub": railway_sub, "email": profile.get("email", ""),
        "name": profile.get("name", ""), "picture": profile.get("picture", ""),
    }
    return RedirectResponse("/", status_code=303)


@app.get("/api/railway/workspaces")
async def railway_workspaces(request: Request):
    user = request.session.get("railway_user")
    if not user:
        raise HTTPException(401, "Connect your Railway account first")
    data = await railway_graphql(
        str(user["sub"]),
        "query { me { workspaces { id name } } }",
    )
    workspaces = (data.get("me") or {}).get("workspaces") or []
    return {"workspaces": workspaces, "count": len(workspaces)}


@app.post("/auth/railway/disconnect")
async def railway_logout(request: Request):
    user = request.session.get("railway_user")
    if user:
        with sqlite3.connect(DB_PATH) as db:
            db.execute("DELETE FROM railway_tokens WHERE railway_sub=?", (str(user["sub"]),))
    request.session.pop("railway_user", None)
    return RedirectResponse("/", status_code=303)


@app.post("/auth/logout")
async def github_logout(request: Request):
    user = request.session.get("github_user")
    if user:
        with sqlite3.connect(DB_PATH) as db:
            db.execute("DELETE FROM github_tokens WHERE github_id=?", (int(user["id"]),))
    request.session.clear()
    return RedirectResponse("/", status_code=303)


WORKER_URL = os.getenv("WORKER_URL", "").strip().rstrip("/")
WORKER_SHARED_SECRET = os.getenv("WORKER_SHARED_SECRET", "").strip()


@app.get("/api/worker/status")
async def worker_status(request: Request):
    if not request.session.get("github_user"):
        raise HTTPException(401, "Connect GitHub first")
    if not WORKER_URL or not WORKER_SHARED_SECRET:
        return {
            "connected": False,
            "runtime_enabled": False,
            "status": "not_configured",
            "message": "Set WORKER_URL and WORKER_SHARED_SECRET in SMART-HOST variables."
        }
    try:
        async with httpx.AsyncClient(timeout=8) as client:
            response = await client.get(
                f"{WORKER_URL}/internal/v1/status",
                headers={"X-Worker-Secret": WORKER_SHARED_SECRET},
            )
        if response.status_code == 401:
            return {"connected": False, "runtime_enabled": False, "status": "unauthorized",
                    "message": "Worker secret does not match. Check both services."}
        if response.status_code != 200:
            return {"connected": False, "runtime_enabled": False, "status": "unavailable",
                    "message": f"Worker returned HTTP {response.status_code}."}
        payload = response.json()
        return {
            "connected": True,
            "runtime_enabled": False,
            "status": "connected",
            "execution_engine": payload.get("execution_engine", "not_configured"),
            "message": "Worker connection verified. Secure isolated execution is not installed yet."
        }
    except httpx.RequestError:
        return {"connected": False, "runtime_enabled": False, "status": "unreachable",
                "message": "Could not reach SMART-WORKER. Check its private URL and port."}
