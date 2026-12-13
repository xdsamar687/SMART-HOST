# SMART HOST

A self-hosted control-plane starter for public Python and Node.js bot hosting.

## Current stage
This repository contains the initial FastAPI dashboard foundation. It does **not** yet execute user repositories. Real deployments require the isolated worker, Docker runtime, queue, persistent storage, authentication, quotas, and abuse controls described below.

## Stack
- Python 3.11+
- FastAPI + Jinja2
- Docker planned for isolated workloads
- GitHub OAuth planned for repository import

## Local development
```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000

## Required before public bot execution
1. Implement GitHub OAuth with state/PKCE and encrypted token storage.
2. Add a separate worker service and job queue.
3. Run each workload in a rootless, isolated container with CPU, memory, PID, disk and network limits.
4. Never mount the Docker socket into the public web application.
5. Enforce per-user quotas, timeouts, audit logs and abuse reporting.
6. Add persistent database and secrets encryption.
7. Add billing/usage controls and operator kill switch.

Do not expose this starter as a public arbitrary-code execution service until these controls are implemented and reviewed.
