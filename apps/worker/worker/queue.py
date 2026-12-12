from __future__ import annotations

import json
import os
import random
import time
from typing import Any

from app.config import settings
from app.observability import log_event, metrics

try:
    import redis
except ImportError:  # pragma: no cover - optional when redis package is absent in minimal test env
    redis = None  # type: ignore[assignment]


def compute_backoff_seconds(attempt: int, *, base: float = 2.0, cap: float = 120.0) -> float:
    # Clamp the exponent: a float * huge int raises OverflowError (attempt >~1000) instead of hitting the cap.
    exp = min(cap, base * (2 ** min(max(0, attempt - 1), 60)))
    jitter = random.uniform(0, min(1.0, exp * 0.25))
    return round(exp + jitter, 3)


class RedisTaskQueue:
    """Tenant-isolated priority queue, DLQ, deduplication, and event stream via Redis."""

    def __init__(self, redis_url: str | None = None, client: Any | None = None) -> None:
        self.redis_url = redis_url or os.getenv("REDIS_URL") or settings.redis_url
        self._client = client

    def _get_client(self) -> Any | None:
        if self._client is not None:
            return self._client
        if redis is None:
            return None
        try:
            self._client = redis.Redis.from_url(self.redis_url, decode_responses=True, socket_timeout=1.5)
            return self._client
        except Exception:
            return None

    def is_available(self) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            return bool(client.ping())
        except Exception:
            return False

    def record_worker_heartbeat(self) -> bool:
        """S29: stamp liveness for the API readiness probe. Best effort, never raises."""
        client = self._get_client()
        if client is None:
            return False
        try:
            client.set("ai:worker:heartbeat", str(time.time()), ex=3600)
            return True
        except Exception:
            return False

    def enqueue_task(self, *, tenant_id: str, task_id: str, priority: int = 3) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            dedup_key = f"ai:dedup:{tenant_id}:{task_id}"
            if not client.set(dedup_key, "1", nx=True, ex=3600):
                return True  # Already queued/deduplicated
            score = float(priority) * 1_000_000_000_000.0 + time.time()
            queue_key = f"ai:queue:{tenant_id}:tasks"
            client.zadd(queue_key, {task_id: score})
            client.sadd("ai:queue:tenants", tenant_id)
            metrics.inc("queue.enqueued")
            return True
        except Exception as exc:
            log_event("redis.enqueue_failed", tenant_id=tenant_id, task_id=task_id, error=str(exc))
            metrics.inc("queue.redis_errors")
            return False

    def dequeue_task(self, tenant_id: str) -> str | None:
        client = self._get_client()
        if client is None:
            return None
        try:
            queue_key = f"ai:queue:{tenant_id}:tasks"
            popped = client.zpopmin(queue_key, 1)
            if not popped:
                return None
            task_id = popped[0][0]
            client.delete(f"ai:dedup:{tenant_id}:{task_id}")
            metrics.inc("queue.dequeued")
            return str(task_id)
        except Exception as exc:
            log_event("redis.dequeue_failed", tenant_id=tenant_id, error=str(exc))
            metrics.inc("queue.redis_errors")
            return None

    def push_dlq(self, *, tenant_id: str, task_id: str, reason: str, payload: dict[str, Any] | None = None) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            dlq_key = f"ai:dlq:{tenant_id}:tasks"
            entry = json.dumps({"task_id": task_id, "reason": reason, "payload": payload or {}, "ts": time.time()}, ensure_ascii=False)
            client.rpush(dlq_key, entry)
            metrics.inc("queue.dlq")
            return True
        except Exception as exc:
            log_event("redis.dlq_failed", tenant_id=tenant_id, task_id=task_id, error=str(exc))
            return False

    def list_dlq(self, *, tenant_id: str, limit: int = 100) -> list[dict[str, Any]] | None:
        """S33: newest-first DLQ entries for one tenant. None when Redis is unavailable."""
        client = self._get_client()
        if client is None:
            return None
        try:
            dlq_key = f"ai:dlq:{tenant_id}:tasks"
            raw = client.lrange(dlq_key, -max(1, min(limit, 500)), -1)
            items: list[dict[str, Any]] = []
            for entry in reversed(raw):
                try:
                    items.append(json.loads(entry))
                except ValueError:
                    items.append({"task_id": None, "reason": "unparseable_entry"})
            return items
        except Exception as exc:
            log_event("redis.dlq_read_failed", tenant_id=tenant_id, error=str(exc))
            return None

    def publish_event(self, *, tenant_id: str, event_type: str, payload_json: str) -> bool:
        client = self._get_client()
        if client is None:
            return False
        try:
            stream_key = f"ai:events:{tenant_id}"
            client.xadd(stream_key, {"event_type": event_type, "payload": payload_json}, maxlen=10000, approximate=True)
            metrics.inc("outbox.published")
            return True
        except Exception as exc:
            log_event("redis.publish_failed", tenant_id=tenant_id, event_type=event_type, error=str(exc))
            metrics.inc("outbox.publish_errors")
            return False
