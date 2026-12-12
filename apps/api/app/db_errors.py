"""Turn database and upstream-HTTP errors that escape a route into the right client status instead of a 500.

Root cause of the weekly error digest (UniqueViolation, CheckViolation, InvalidTextRepresentation, HTTPStatusError):
nothing caught them, so a duplicate, an out-of-range value or a malformed id became an unhandled 500. Each is a
client-side or upstream condition. The log line keeps the class and the constraint name, never the SQL or the values."""
from __future__ import annotations

import sqlite3
from typing import Any

import httpx
from fastapi import FastAPI, Request

from app.envelope import error_response
from app.observability import log_event

try:
    from psycopg import errors as pgerr
    from psycopg import DataError as PgDataError
except ImportError:  # pragma: no cover
    pgerr = None  # type: ignore[assignment]
    PgDataError = None  # type: ignore[assignment,misc]


def _constraint(exc: Exception) -> str | None:
    diag = getattr(exc, "diag", None)
    name = getattr(diag, "constraint_name", None)
    return str(name)[:80] if name else None


def _respond(request: Request, exc: Exception, status: int, code: str, message: str) -> Any:
    log_event("http.db_error", method=request.method, path=request.url.path, error_type=type(exc).__name__, constraint=_constraint(exc), status=status)
    return error_response(request, status_code=status, code=code, message=message)


def sqlite_status(exc: sqlite3.IntegrityError) -> tuple[int, str, str]:
    m = str(exc).upper()
    if "UNIQUE" in m or "PRIMARY KEY" in m:
        return 409, "CONFLICT", "That already exists"
    if "FOREIGN KEY" in m:
        return 409, "CONFLICT", "That refers to something that does not exist or is still in use"
    return 422, "VALIDATION_ERROR", "A value is missing or out of range"


def register_db_error_handlers(app: FastAPI) -> None:
    def add(exc_class: type[Exception], status: int, code: str, message: str) -> None:
        @app.exception_handler(exc_class)
        async def _h(request: Request, exc: Exception, _s: int = status, _c: str = code, _m: str = message):  # noqa: ANN202
            return _respond(request, exc, _s, _c, _m)

    if pgerr is not None:
        add(pgerr.UniqueViolation, 409, "CONFLICT", "That already exists")
        add(pgerr.ForeignKeyViolation, 409, "CONFLICT", "That refers to something that does not exist or is still in use")
        add(pgerr.CheckViolation, 422, "VALIDATION_ERROR", "A value is out of the allowed range")
        add(pgerr.NotNullViolation, 422, "VALIDATION_ERROR", "A required value is missing")
        add(pgerr.InvalidTextRepresentation, 422, "VALIDATION_ERROR", "A value or id has an invalid format")
        add(PgDataError, 422, "VALIDATION_ERROR", "A value is too long or out of range")
    add(httpx.TimeoutException, 504, "UPSTREAM_TIMEOUT", "An upstream service timed out, try again")
    add(httpx.HTTPStatusError, 502, "UPSTREAM_ERROR", "An upstream service returned an error, try again")

    @app.exception_handler(sqlite3.IntegrityError)
    async def _sqlite(request: Request, exc: sqlite3.IntegrityError):  # noqa: ANN202
        status, code, message = sqlite_status(exc)
        return _respond(request, exc, status, code, message)
