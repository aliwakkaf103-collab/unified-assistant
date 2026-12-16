from __future__ import annotations

import hmac
import json
import os
import sys
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from worker.skill_sandbox import (  # noqa: E402
    SkillSandboxRunner,
    SkillSandboxUnavailableError,
    SkillSandboxViolation,
    detect_isolation_backend,
)

app = FastAPI(title="A30 Isolated Skill Runner", version="2.0.0")


class RunnerExecuteRequest(BaseModel):
    tenant_id: str = Field(min_length=1)
    manifest: dict[str, Any]
    inputs: dict[str, Any] = Field(default_factory=dict)
    approval_valid: bool = False


@app.get("/health")
def health() -> dict[str, str]:
    backend = detect_isolation_backend()
    return {"status": "ok", "isolation_backend": backend}


def _require_runner_token(token: str | None) -> None:
    """Shared-secret gate for /execute (the body carries approval_valid, so it must not be callable anonymously).

    SKILL_RUNNER_TOKEN set: the X-Runner-Token header must match (constant-time).
    Unset: allowed only outside staging/production; in staging/production the runner fails closed.
    """
    expected = os.getenv("SKILL_RUNNER_TOKEN", "").strip()
    if not expected:
        if os.getenv("APP_ENV", "development").lower() in {"production", "staging"}:
            raise HTTPException(status_code=503, detail="Skill runner is not configured (SKILL_RUNNER_TOKEN missing)")
        return
    if not token or not hmac.compare_digest(token.encode("utf-8"), expected.encode("utf-8")):
        raise HTTPException(status_code=401, detail="Invalid runner token")


@app.post("/execute")
def execute(body: RunnerExecuteRequest, x_runner_token: str | None = Header(default=None)) -> dict[str, Any]:
    _require_runner_token(x_runner_token)
    runner = SkillSandboxRunner()
    try:
        res = runner.execute_skill(
            tenant_id=body.tenant_id,
            manifest=body.manifest,
            inputs=body.inputs,
            approval_valid=body.approval_valid,
        )
        return {
            "ok": res.ok,
            "output": res.output,
            "error": res.error,
            "duration_ms": res.duration_ms,
            "sandbox_runtime": res.sandbox_runtime,
        }
    except SkillSandboxUnavailableError as exc:
        raise HTTPException(status_code=503, detail=str(exc))
    except SkillSandboxViolation as exc:
        raise HTTPException(status_code=403, detail=str(exc))
