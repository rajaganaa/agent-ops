"""
Cloud Run entrypoint. Exposes POST /run so the CLI (and, in v2, other triggers)
can invoke the graph over HTTP. Deploy with --no-allow-unauthenticated and have
callers send a GCP identity token (see cli/run.py).
"""
import asyncio
import time

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel

from graph import run_once

app = FastAPI(title="ops-agent-coordinator")


class RunRequest(BaseModel):
    repo_name: str
    recipient_email: str


class RunResponse(BaseModel):
    status: str
    error: str | None = None
    elapsed_seconds: float
    summary: list | None = None  # only populated when debug=true, for eval diffing


@app.post("/run", response_model=RunResponse)
async def run(req: RunRequest, debug: bool = False):
    start = time.monotonic()
    try:
        result = await asyncio.wait_for(
            run_once(req.repo_name, req.recipient_email, return_summary=debug), timeout=55
        )
    except asyncio.TimeoutError:
        raise HTTPException(status_code=504, detail="graph exceeded 55s budget")
    elapsed = time.monotonic() - start
    return RunResponse(elapsed_seconds=elapsed, **result)


@app.get("/healthz")
async def healthz():
    return {"ok": True}
