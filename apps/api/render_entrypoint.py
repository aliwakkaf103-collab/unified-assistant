from __future__ import annotations

import os
import signal
import subprocess
import sys
import time
from urllib.parse import quote, unquote, urlsplit, urlunsplit


def _stop_process(process: subprocess.Popen[bytes] | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=5)


def main() -> None:
    migration_url = os.environ.get("MIGRATION_DATABASE_URL", "").strip()
    password = os.environ.get("POSTGRES_APP_PASSWORD", "")
    host = os.environ.get("DB_HOST", "").strip()
    port = os.environ.get("DB_PORT", "").strip()
    database = os.environ.get("DB_NAME", "").strip()
    neon_migration_url = os.environ.get("A30_NEON_MIGRATION_URL", "").strip()

    app_host = host
    app_port = port
    if neon_migration_url:
        parsed = urlsplit(neon_migration_url)
        if parsed.scheme not in {"postgres", "postgresql"} or not parsed.hostname:
            raise SystemExit("A30_NEON_MIGRATION_URL is not a valid PostgreSQL URL")
        from infra.backup.migrate_render_to_neon import migrate_render_to_neon, migration_already_completed

        if migration_already_completed(neon_migration_url):
            # The Neon snapshot is verified: boot from it without touching the
            # Render source, which may be expired or absent on a new host.
            print("Neon migration marker is complete; skipping the Render source database.", flush=True)
        else:
            if not migration_url.startswith(("postgres://", "postgresql://")):
                raise SystemExit("MIGRATION_DATABASE_URL must be a Render PostgreSQL connection string")
            migrate_render_to_neon(migration_url, neon_migration_url, password)
        migration_url = neon_migration_url
        app_host = parsed.hostname
        app_port = str(parsed.port or 5432)
        database = unquote(parsed.path.lstrip("/"))
        if not database:
            raise SystemExit("A30_NEON_MIGRATION_URL must include a database name")
    elif not migration_url.startswith(("postgres://", "postgresql://")):
        raise SystemExit("MIGRATION_DATABASE_URL must be a Render PostgreSQL connection string")

    if len(password) < 24:
        raise SystemExit("Database runtime credentials are incomplete")

    try:
        parsed_migration = urlsplit(migration_url)
        url_port = parsed_migration.port
    except ValueError:
        raise SystemExit("Invalid migration database URL") from None
    app_host = app_host or parsed_migration.hostname
    app_port = app_port or str(url_port or 5432)
    database = database or unquote(parsed_migration.path.lstrip("/"))
    if not app_host or not database:
        raise SystemExit("Database runtime credentials are incomplete")
    if not app_port.isascii() or not app_port.isdigit() or not 1 <= int(app_port) <= 65535:
        raise SystemExit("Invalid database port")
    app_netloc = (
        "ai_app_user:"
        + quote(password, safe="")
        + "@"
        + (f"[{app_host}]" if ":" in app_host else app_host)
        + ":"
        + app_port
    )
    app_url = urlunsplit(("postgresql", app_netloc, "/" + quote(database, safe=""), parsed_migration.query, ""))

    # Apply schema changes with the managed database owner, then run both
    # API and queue consumer with the restricted ai_app_user role.
    child_env = dict(os.environ, DATABASE_URL=app_url)
    # Reject incomplete production configuration before changing schema.
    subprocess.run(
        [sys.executable, "-c", "from app.config import validate_security_config; validate_security_config()"],
        cwd="/app", env=child_env, check=True,
    )
    subprocess.run(
        ["alembic", "-c", "migrations/alembic.ini", "upgrade", "head"],
        cwd="/app",
        env=dict(os.environ, DATABASE_URL=migration_url),
        check=True,
    )

    maintenance_mode = os.environ.get("A30_MAINTENANCE_MODE", "false").lower() in {"1", "true", "yes"}
    # A30_WORKER_DISABLED runs the API alone WITHOUT the API's maintenance 503 (small hosts, mirrors).
    worker_disabled = maintenance_mode or os.environ.get("A30_WORKER_DISABLED", "false").lower() in {"1", "true", "yes"}
    worker = None if worker_disabled else subprocess.Popen(
        [sys.executable, "-m", "worker.main"],
        cwd="/app",
        env=child_env,
    )
    api = subprocess.Popen(
        [
            sys.executable,
            "-m",
            "uvicorn",
            "app.main:app",
            "--host",
            # Render routes ingress to the container; loopback would make the API unreachable.
            "0.0.0.0",  # nosec B104 - intentional container bind behind Render ingress.
            "--port",
            os.environ.get("PORT", "10000"),
        ],
        cwd="/app",
        env=child_env,
    )

    stopping = False

    def request_stop(_signum: int, _frame: object) -> None:
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGTERM, request_stop)
    signal.signal(signal.SIGINT, request_stop)

    try:
        while not stopping:
            api_code = api.poll()
            if api_code is not None:
                raise SystemExit(api_code)
            if not worker_disabled and worker is not None and worker.poll() is not None:
                print("Background worker exited; restarting queue consumer", flush=True)
                worker = subprocess.Popen(
                    [sys.executable, "-m", "worker.main"],
                    cwd="/app",
                    env=child_env,
                )
            time.sleep(2)
    finally:
        _stop_process(api)
        _stop_process(worker)


if __name__ == "__main__":
    main()
