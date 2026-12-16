"""Op 12 device pairing: one-time pairing code, commands-only device token, revoke.

Flow: an authenticated user enrolls a device (existing endpoint), asks for a pairing code, the phone
exchanges the code (once, short TTL) for a device token. The token only authenticates the two
/api/v1/device/commands routes; it is rejected everywhere else. Revoking the device kills its token.
Only SHA-256 hashes of codes and tokens are stored.
"""
from __future__ import annotations

import hmac
import json
import secrets
from typing import Any
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, Header, Request
from pydantic import BaseModel, Field

from app.db import db_session
from app.device_signing import SIGNATURE_ALG, public_key_b64, sign_command
from app.device_command_policy import (
    COMMAND_ALLOWLIST,
    validate_command_payload,
    DEFAULT_TIMEOUT_SECONDS,
    MAX_TIMEOUT_SECONDS,
    command_requires_approval,
    expire_due_commands,
)
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import is_past, record_audit_event, utc_after, utc_now
from app.client_ip import client_ip as client_ip_of
from app.rate_limit import auth_rate_limiter
from app.security import hash_token
from domain import TenantContext

router = APIRouter()

CODE_TTL_SECONDS = 600
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # no 0/O/1/I
TOKEN_PREFIX = "dvt"
TOKEN_SCOPE = "commands"
MAX_PENDING_COMMANDS = 50


class PairRequest(BaseModel):
    tenant_slug: str = Field(min_length=1, max_length=64)
    code: str = Field(min_length=4, max_length=32)


class CommandCreateRequest(BaseModel):
    kind: str = Field(pattern=r"^[a-z][a-z0-9_.]{0,39}$")
    payload: dict[str, Any] = Field(default_factory=dict)
    timeout_seconds: int = Field(default=DEFAULT_TIMEOUT_SECONDS, ge=10, le=MAX_TIMEOUT_SECONDS)


class CommandResultRequest(BaseModel):
    status: str = Field(pattern=r"^(done|failed)$")
    result: dict[str, Any] = Field(default_factory=dict)


def _normalize_code(raw: str) -> str:
    return "".join(ch for ch in raw.upper() if ch.isalnum())


def _new_code() -> str:
    raw = "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))
    return f"{raw[:4]}-{raw[4:]}"


def _get_device(conn: Any, tenant_id: str, device_id: str) -> dict[str, Any]:
    try:
        UUID(device_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Device not found")
    row = conn.execute("SELECT id, status FROM devices WHERE id = ? AND tenant_id = ?", (device_id, tenant_id)).fetchone()
    if not row:
        raise ApiError(404, "NOT_FOUND", "Device not found")
    return dict(row)


@router.post("/api/v1/devices/{device_id}/pairing-code", status_code=201, summary="Create one-time device pairing code", tags=["Devices"])
def create_pairing_code(request: Request, device_id: str, ctx: TenantContext = Depends(require_perm("device:write"))):
    code = _new_code()
    expires_at = utc_after(seconds=CODE_TTL_SECONDS, hours=0)
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        dev = _get_device(conn, ctx.tenant_id, device_id)
        if dev["status"] == "revoked":
            raise ApiError(409, "CONFLICT", "Device is revoked; enroll it again")
        # One live code per device: a new code replaces any unused older one.
        conn.execute(
            "UPDATE device_pairing_codes SET used_at = ? WHERE tenant_id = ? AND device_id = ? AND used_at IS NULL",
            (now, ctx.tenant_id, device_id),
        )
        conn.execute(
            "INSERT INTO device_pairing_codes (id, tenant_id, device_id, code_hash, created_by, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (str(uuid4()), ctx.tenant_id, device_id, hash_token(_normalize_code(code)), ctx.user_id, expires_at, now),
        )
        slug_row = conn.execute("SELECT slug FROM tenants WHERE id = ?", (ctx.tenant_id,)).fetchone()
        tenant_slug = str(slug_row["slug"]) if slug_row else ""
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="device.pairing_code_created",
            resource_type="device", resource_id=device_id, outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
        )
    return ok_response(request, {"device_id": device_id, "code": code, "expires_at": expires_at, "ttl_seconds": CODE_TTL_SECONDS, "tenant_slug": tenant_slug}, status_code=201)


@router.post("/api/v1/devices/pair", summary="Exchange a pairing code for a commands-only device token", tags=["Devices"])
def pair_device(request: Request, body: PairRequest):
    client_ip = client_ip_of(request)
    ok, retry_after = auth_rate_limiter.allow(f"devpair:{client_ip}", limit=10)
    if not ok:
        raise ApiError(429, "RATE_LIMITED", f"Too many pairing attempts, retry in {retry_after}s")
    invalid = ApiError(400, "INVALID_PAIRING_CODE", "Pairing code is invalid, expired or already used")
    code_hash = hash_token(_normalize_code(body.code))
    with db_session() as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = ? AND status = 'active'", (body.tenant_slug,)).fetchone()
    if not tenant:
        raise invalid
    tenant_id = str(tenant["id"])
    with db_session(tenant_id=tenant_id) as conn:
        row = conn.execute(
            "SELECT id, device_id, code_hash, expires_at, used_at FROM device_pairing_codes WHERE tenant_id = ? AND code_hash = ?",
            (tenant_id, code_hash),
        ).fetchone()
        if not row or row["used_at"] is not None or is_past(row["expires_at"]) or not hmac.compare_digest(str(row["code_hash"]), code_hash):
            raise invalid
        dev = conn.execute("SELECT id, status FROM devices WHERE id = ? AND tenant_id = ?", (str(row["device_id"]), tenant_id)).fetchone()
        if not dev or dev["status"] == "revoked":
            raise invalid
        now = utc_now()
        # Atomic single use: only the request that flips used_at from NULL wins.
        used = conn.execute("UPDATE device_pairing_codes SET used_at = ? WHERE id = ? AND used_at IS NULL", (now, str(row["id"])))
        if used.rowcount != 1:
            raise invalid
        device_id = str(row["device_id"])
        token = f"{TOKEN_PREFIX}.{tenant_id}.{secrets.token_urlsafe(32)}"
        conn.execute(
            "INSERT INTO device_tokens (id, tenant_id, device_id, token_hash, scope, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid4()), tenant_id, device_id, hash_token(token), TOKEN_SCOPE, now),
        )
        conn.execute("UPDATE devices SET last_seen_at = ?, updated_at = ? WHERE id = ?", (now, now, device_id))
        record_audit_event(
            conn, tenant_id=tenant_id, actor_type="system", actor_id=device_id, action="device.paired", metadata={"actor_kind": "device"},
            resource_type="device", resource_id=device_id, outcome="success",
        )
    reply = {"device_id": device_id, "device_token": token, "scope": TOKEN_SCOPE, "token_type": "device"}
    pub = public_key_b64()
    if pub:
        reply["signing_public_key"] = pub
        reply["signature_alg"] = SIGNATURE_ALG
    return ok_response(request, reply)


@router.post("/api/v1/devices/{device_id}/revoke", summary="Revoke a device and its token", tags=["Devices"])
def revoke_device(request: Request, device_id: str, ctx: TenantContext = Depends(require_perm("device:write"))):
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _get_device(conn, ctx.tenant_id, device_id)
        conn.execute("UPDATE devices SET status = 'revoked', updated_at = ? WHERE id = ? AND tenant_id = ?", (now, device_id, ctx.tenant_id))
        tokens = conn.execute(
            "UPDATE device_tokens SET revoked_at = ? WHERE tenant_id = ? AND device_id = ? AND revoked_at IS NULL", (now, ctx.tenant_id, device_id)
        ).rowcount
        conn.execute("UPDATE device_pairing_codes SET used_at = ? WHERE tenant_id = ? AND device_id = ? AND used_at IS NULL", (now, ctx.tenant_id, device_id))
        conn.execute(
            "UPDATE device_commands SET status = 'failed', result = ? WHERE tenant_id = ? AND device_id = ? AND status IN ('queued', 'delivered')",
            (json.dumps({"error": "device_revoked"}), ctx.tenant_id, device_id),
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="device.revoked",
            resource_type="device", resource_id=device_id, outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
            metadata={"tokens_revoked": int(tokens or 0)},
        )
    return ok_response(request, {"id": device_id, "status": "revoked", "tokens_revoked": int(tokens or 0)})


@router.get("/api/v1/devices/pairing-status", summary="Pairing state per device", tags=["Devices"])
def pairing_status(request: Request, ctx: TenantContext = Depends(require_perm("device:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        rows = conn.execute(
            "SELECT device_id, COUNT(*) AS active_tokens, MAX(last_used_at) AS last_used_at FROM device_tokens WHERE tenant_id = ? AND revoked_at IS NULL GROUP BY device_id",
            (ctx.tenant_id,),
        ).fetchall()
    items = {str(r["device_id"]): {"paired": True, "active_tokens": int(r["active_tokens"]), "last_used_at": r["last_used_at"]} for r in rows}
    return ok_response(request, {"items": items})


@router.post("/api/v1/devices/{device_id}/commands", status_code=201, summary="Queue a command for a paired device", tags=["Devices"])
def queue_command(request: Request, device_id: str, body: CommandCreateRequest, ctx: TenantContext = Depends(require_perm("device:write"))):
    if len(json.dumps(body.payload, default=str)) > 4096:
        raise ApiError(422, "VALIDATION_ERROR", "payload too large (max 4 KB)")
    # Op 14: kind must be allowlisted; messages/calls/payments kinds wait for an
    # explicit web-UI approval (pending_approval) before the device can ever see them.
    if body.kind not in COMMAND_ALLOWLIST:
        raise ApiError(400, "COMMAND_NOT_ALLOWED", "Command kind is not on the device-command allowlist")
    payload_error = validate_command_payload(body.kind, body.payload)
    if payload_error:
        raise ApiError(422, "VALIDATION_ERROR", payload_error)
    status = "pending_approval" if command_requires_approval(body.kind) else "queued"
    cmd_id = str(uuid4())
    expires_at = utc_after(seconds=body.timeout_seconds, hours=0)
    with db_session(tenant_id=ctx.tenant_id) as conn:
        dev = _get_device(conn, ctx.tenant_id, device_id)
        if dev["status"] == "revoked":
            raise ApiError(409, "CONFLICT", "Device is revoked")
        pending = conn.execute(
            "SELECT COUNT(*) AS n FROM device_commands WHERE tenant_id = ? AND device_id = ? AND status IN ('queued', 'pending_approval')", (ctx.tenant_id, device_id)
        ).fetchone()["n"]
        if int(pending) >= MAX_PENDING_COMMANDS:
            raise ApiError(429, "RATE_LIMITED", "Too many queued commands for this device")
        created_at = utc_now()
        signature = sign_command(
            tenant_id=ctx.tenant_id, device_id=device_id, command_id=cmd_id, kind=body.kind, payload=body.payload, created_at=created_at
        )
        conn.execute(
            "INSERT INTO device_commands (id, tenant_id, device_id, kind, payload, status, timeout_seconds, expires_at, created_by, created_at, signature) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
            (cmd_id, ctx.tenant_id, device_id, body.kind, json.dumps(body.payload), status, body.timeout_seconds, expires_at, ctx.user_id, created_at, signature),
        )
        record_audit_event(
            conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="device.command_queued",
            resource_type="device", resource_id=device_id, outcome="success", correlation_id=ctx.correlation_id, trace_id=ctx.trace_id,
            metadata={"command_id": cmd_id, "kind": body.kind, "status": status},
        )
    return ok_response(request, {"id": cmd_id, "device_id": device_id, "kind": body.kind, "status": status, "expires_at": expires_at}, status_code=201)


def _cmd_row(r: Any) -> dict[str, Any]:
    d = dict(r)
    for key in ("payload", "result"):
        v = d.get(key)
        if isinstance(v, str):
            try:
                d[key] = json.loads(v)
            except ValueError:
                d[key] = {}
    return d


@router.get("/api/v1/devices/{device_id}/commands", summary="List commands for a device", tags=["Devices"])
def list_device_commands(request: Request, device_id: str, ctx: TenantContext = Depends(require_perm("device:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        _get_device(conn, ctx.tenant_id, device_id)
        expire_due_commands(conn, ctx.tenant_id)
        rows = conn.execute(
            "SELECT id, device_id, kind, payload, status, result, timeout_seconds, expires_at, decision_by, decision_at, decision_reason, created_at, delivered_at, completed_at FROM device_commands WHERE tenant_id = ? AND device_id = ? ORDER BY created_at DESC LIMIT 50",
            (ctx.tenant_id, device_id),
        ).fetchall()
    return ok_response(request, {"items": [_cmd_row(r) for r in rows]})


class DeviceContext(BaseModel):
    tenant_id: str
    device_id: str
    token_id: str
    scope: str


def get_device_context(authorization: str | None = Header(default=None)) -> DeviceContext:
    """Authenticate a device token. Accepts ONLY `Bearer dvt.<tenant>.<secret>`; user JWTs are refused here."""
    if not authorization or not authorization.lower().startswith("bearer "):
        raise ApiError(401, "UNAUTHENTICATED", "Missing device token")
    token = authorization[7:].strip()
    parts = token.split(".")
    if len(parts) != 3 or parts[0] != TOKEN_PREFIX:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid device token")
    try:
        tenant_id = str(UUID(parts[1]))
    except ValueError:
        raise ApiError(401, "UNAUTHENTICATED", "Invalid device token")
    with db_session(tenant_id=tenant_id) as conn:
        row = conn.execute(
            "SELECT t.id, t.device_id, t.scope, t.revoked_at, d.status AS device_status FROM device_tokens t JOIN devices d ON d.id = t.device_id WHERE t.tenant_id = ? AND t.token_hash = ?",
            (tenant_id, hash_token(token)),
        ).fetchone()
        if not row or row["revoked_at"] is not None or row["device_status"] == "revoked" or row["scope"] != TOKEN_SCOPE:
            raise ApiError(401, "UNAUTHENTICATED", "Invalid device token")
        now = utc_now()
        conn.execute("UPDATE device_tokens SET last_used_at = ? WHERE id = ?", (now, str(row["id"])))
        conn.execute("UPDATE devices SET last_seen_at = ? WHERE id = ?", (now, str(row["device_id"])))
    return DeviceContext(tenant_id=tenant_id, device_id=str(row["device_id"]), token_id=str(row["id"]), scope=str(row["scope"]))


@router.get("/api/v1/device/commands", summary="Device polls its queued commands (device token only)", tags=["Device"])
def device_poll_commands(request: Request, dev: DeviceContext = Depends(get_device_context)):
    now = utc_now()
    with db_session(tenant_id=dev.tenant_id) as conn:
        # Op 13: sweep timed-out commands first; pending_approval is never selected.
        expire_due_commands(conn, dev.tenant_id)
        rows = conn.execute(
            "SELECT id, device_id, kind, payload, status, expires_at, created_at, signature FROM device_commands WHERE tenant_id = ? AND device_id = ? AND status = 'queued' ORDER BY created_at ASC LIMIT 20",
            (dev.tenant_id, dev.device_id),
        ).fetchall()
        items = [_cmd_row(r) for r in rows]
        for it in items:
            it["tenant_id"] = dev.tenant_id
            it["signature_alg"] = SIGNATURE_ALG if it.get("signature") else None
            conn.execute("UPDATE device_commands SET status = 'delivered', delivered_at = ? WHERE id = ? AND status = 'queued'", (now, it["id"]))
            it["status"] = "delivered"
    return ok_response(request, {"items": items})


@router.post("/api/v1/device/commands/{command_id}/result", summary="Device reports a command result (device token only)", tags=["Device"])
def device_command_result(request: Request, command_id: str, body: CommandResultRequest, dev: DeviceContext = Depends(get_device_context)):
    try:
        UUID(command_id)
    except ValueError:
        raise ApiError(404, "NOT_FOUND", "Command not found")
    if len(json.dumps(body.result, default=str)) > 4096:
        raise ApiError(422, "VALIDATION_ERROR", "result too large (max 4 KB)")
    with db_session(tenant_id=dev.tenant_id) as conn:
        expire_due_commands(conn, dev.tenant_id)
        upd = conn.execute(
            "UPDATE device_commands SET status = ?, result = ?, completed_at = ? WHERE id = ? AND tenant_id = ? AND device_id = ? AND status = 'delivered'",
            (body.status, json.dumps(body.result), utc_now(), command_id, dev.tenant_id, dev.device_id),
        )
        if upd.rowcount != 1:
            row = conn.execute("SELECT status FROM device_commands WHERE id = ? AND tenant_id = ? AND device_id = ?", (command_id, dev.tenant_id, dev.device_id)).fetchone()
            if row and row["status"] == "expired":
                raise ApiError(409, "CONFLICT", "Command expired before the result arrived")
            raise ApiError(404, "NOT_FOUND", "Command not found or not awaiting a result")
    return ok_response(request, {"id": command_id, "status": body.status})
