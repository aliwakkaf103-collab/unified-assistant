from __future__ import annotations

import re
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.encoders import jsonable_encoder
from fastapi.openapi.utils import get_openapi
from fastapi.responses import JSONResponse

SCHEMA_VERSION = "1.0"


REQUEST_ID_MAX_LEN = 128
_REQUEST_ID_SAFE = re.compile(r"^[A-Za-z0-9._:+-]+$")


def sanitize_request_id(value: str | None) -> str | None:
    """Return the client-supplied request id if it is safe to echo, else None.

    X-Request-ID is attacker-controlled text that gets echoed into response
    headers and written into structured logs; only accept a bounded,
    printable, whitespace-free token.
    """
    if not value or len(value) > REQUEST_ID_MAX_LEN:
        return None
    if not _REQUEST_ID_SAFE.match(value):
        return None
    return value


def get_request_id(request: Request) -> str:
    return (
        getattr(request.state, "request_id", None)
        or sanitize_request_id(request.headers.get("X-Request-ID"))
        or str(uuid4())
    )


def ok_response(request: Request, data: Any, *, status_code: int = 200) -> JSONResponse:
    payload = {
        "data": jsonable_encoder(data),
        "meta": {
            "request_id": get_request_id(request),
            "schema_version": SCHEMA_VERSION,
        },
    }
    return JSONResponse(status_code=status_code, content=payload)


# S28: last line of defence. No 4xx/5xx body may carry a stack trace, SQL text, a file path or an exception class name.
_LEAK_PATTERNS = (
    re.compile(r"Traceback \(most recent call last\)"),
    re.compile(r"File \"[^\"]+\", line \d+"),
    re.compile(r"\b(SELECT\s.+\sFROM|INSERT\s+INTO|UPDATE\s+\w+\s+SET|DELETE\s+FROM|CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE)\b", re.I | re.S),
    re.compile(r"(?:^|[\s'\"(=])(?:/(?:[\w.-]+/)+[\w.-]+|[A-Za-z]:\\[\w .\\-]+)"),
    re.compile(r"\b[A-Za-z_][\w.]*(?:Error|Exception|Exit)\b"),
    re.compile(r"\b(?:psycopg|sqlite3|sqlalchemy|asyncpg)\b", re.I),
)
SAFE_ERROR_MESSAGE = "Request could not be completed"


def _leaks(text: str) -> bool:
    return any(p.search(text) for p in _LEAK_PATTERNS)


def scrub_error_text(value: Any, *, fallback: str = SAFE_ERROR_MESSAGE) -> Any:
    if isinstance(value, str):
        return fallback if _leaks(value) else value
    if isinstance(value, dict):
        return {k: scrub_error_text(v, fallback="[redacted]") for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub_error_text(v, fallback="[redacted]") for v in value]
    return value


def error_response(
    request: Request,
    *,
    status_code: int,
    code: str,
    message: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> JSONResponse:
    payload = {
        "error": {
            "code": code,
            "message": scrub_error_text(message),
            "details": scrub_error_text(jsonable_encoder(details if details is not None else {})),
        },
        "meta": {
            "request_id": get_request_id(request),
            "schema_version": SCHEMA_VERSION,
        },
    }
    return JSONResponse(status_code=status_code, content=payload)


def build_openapi_schema(app: FastAPI) -> dict[str, Any]:
    if app.openapi_schema:
        return app.openapi_schema

    schema = get_openapi(
        title=app.title,
        version=app.version,
        description=(
            "A30 AI Executive Platform API v1. "
            "All responses use a unified {data, meta} or {error, meta} envelope."
        ),
        routes=app.routes,
    )
    schema["openapi"] = "3.1.0"

    components = schema.setdefault("components", {})
    components["securitySchemes"] = {
        "BearerAuth": {
            "type": "http",
            "scheme": "bearer",
            "bearerFormat": "JWT",
            "description": "Access token for Android/API clients",
        },
        "CookieAuth": {
            "type": "apiKey",
            "in": "cookie",
            "name": "ai_access_token",
            "description": "HttpOnly access token cookie for Web Console",
        },
        "CSRFHeader": {
            "type": "apiKey",
            "in": "header",
            "name": "X-CSRF-Token",
            "description": "Required on mutating cookie-authenticated requests",
        },
    }

    schemas = components.setdefault("schemas", {})
    schemas.setdefault(
        "ResponseMeta",
        {
            "type": "object",
            "required": ["request_id", "schema_version"],
            "properties": {
                "request_id": {"type": "string", "example": "7c9e6679-7425-40de-944b-e07fc1f90ae7"},
                "schema_version": {"type": "string", "example": "1.0"},
            },
        },
    )
    schemas.setdefault(
        "ErrorEnvelope",
        {
            "type": "object",
            "required": ["error", "meta"],
            "properties": {
                "error": {
                    "type": "object",
                    "required": ["code", "message", "details"],
                    "properties": {
                        "code": {"type": "string", "example": "VALIDATION_ERROR"},
                        "message": {"type": "string", "example": "Invalid request payload"},
                        "details": {"type": "object"},
                    },
                },
                "meta": {"$ref": "#/components/schemas/ResponseMeta"},
            },
        },
    )

    public_paths = {
        "/api/v1/health/live",
        "/api/v1/health/ready",
        "/api/v1/auth/register",
        "/api/v1/auth/session",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
    }

    for path, methods in schema.get("paths", {}).items():
        for method, op in methods.items():
            if not isinstance(op, dict):
                continue
            if path not in public_paths:
                op.setdefault("security", [{"BearerAuth": []}, {"CookieAuth": [], "CSRFHeader": []}])
            responses = op.setdefault("responses", {})
            for status_code, desc in [("401", "Unauthenticated"), ("403", "Forbidden / CSRF"), ("500", "Internal Error")]:
                responses.setdefault(
                    status_code,
                    {
                        "description": desc,
                        "content": {
                            "application/json": {
                                "schema": {"$ref": "#/components/schemas/ErrorEnvelope"},
                            }
                        },
                    },
                )

    app.openapi_schema = schema
    return schema
