"""Optional in-process worker for single-service free hosting (flag A30_EMBEDDED_WORKER).

The Railway mirror has no Redis and no second service, so the worker never ran there. With the flag on, the
API starts the normal worker loop in a daemon thread. To keep the free Neon compute suspended it sleeps long
when idle (A30_EMBEDDED_WORKER_IDLE_SECONDS, default 1500) and is woken at once by `poke()` after a task
create/retry request. Off by default. Run only one API replica with it on.
"""

from __future__ import annotations

from app.envutil import env_float

import os
import threading
import time

from app.observability import log_event

_stop = threading.Event()
_wake = threading.Event()
_thread: threading.Thread | None = None
LOCAL_HEARTBEAT: dict[str, float | None] = {"at": None}


def enabled() -> bool:
    return os.getenv("A30_EMBEDDED_WORKER", "false").strip().lower() in {"1", "true", "yes", "on"}


def idle_seconds() -> float:
    try:
        return max(30.0, env_float("A30_EMBEDDED_WORKER_IDLE_SECONDS", 1500))
    except ValueError:
        return 1500.0


def poke() -> None:
    """Wake the loop now (a task was created or changed). Cheap and safe when the worker is off."""
    _wake.set()


def beat() -> None:
    LOCAL_HEARTBEAT["at"] = time.time()


def local_heartbeat_age_seconds() -> int | None:
    at = LOCAL_HEARTBEAT["at"]
    return None if at is None else max(0, int(time.time() - at))


def wait_for_work(delay: float) -> None:
    """Sleep up to `delay` seconds, but return early on poke() or stop."""
    # Beat in memory every 30 s while idle (no DB touch, Neon can still suspend) so /readyz and the
    # dashboard do not report a stopped executor during the long idle sleep.
    deadline = time.monotonic() + delay
    while not _stop.is_set():
        beat()
        remaining = deadline - time.monotonic()
        if remaining <= 0 or _wake.wait(timeout=min(30.0, remaining)):
            break
    _wake.clear()


def should_stop() -> bool:
    return _stop.is_set()


def start() -> bool:
    global _thread
    if not enabled() or (_thread is not None and _thread.is_alive()):
        return False
    from worker.main import run_forever  # imported late: the worker package is only needed when the flag is on

    _stop.clear()
    _thread = threading.Thread(target=run_forever, kwargs={"embedded": True}, name="a30-embedded-worker", daemon=True)
    _thread.start()
    log_event("embedded_worker.started", idle_seconds=idle_seconds())
    return True


def stop() -> None:
    _stop.set()
    _wake.set()
