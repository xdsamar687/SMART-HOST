import hmac
import os
from fastapi import FastAPI, Header, HTTPException

app = FastAPI(title="SMART-WORKER", version="0.1.0")

WORKER_SHARED_SECRET = os.getenv("WORKER_SHARED_SECRET", "")

@app.get("/health")
def health():
    return {"status": "ok", "service": "SMART-WORKER", "runtime": "control-worker"}

@app.get("/internal/v1/status")
def internal_status(x_worker_secret: str = Header(default="")):
    if not WORKER_SHARED_SECRET:
        raise HTTPException(status_code=503, detail="Worker secret is not configured")
    if not hmac.compare_digest(x_worker_secret, WORKER_SHARED_SECRET):
        raise HTTPException(status_code=401, detail="Unauthorized")
    return {
        "status": "ready",
        "service": "SMART-WORKER",
        "execution_engine": "not_configured",
        "message": "Isolated bot runner is not connected yet."
    }
