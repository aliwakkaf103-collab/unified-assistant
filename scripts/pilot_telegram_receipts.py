"""Inspect bounded Telegram pilot receipt counts without showing IDs or contents.

This is an off-line/synthetic review tool, not a way to retry or clear a receipt.
Run with the dedicated pilot Redis URL in PILOT_RECEIPT_REDIS_URL.
"""
from __future__ import annotations

import json
import os
import re

from redis import Redis
from redis.exceptions import RedisError

_PREFIX = 'unified-pilot:telegram:receipt:'
_PHASE = re.compile(r'[0-9a-f]{64}:(pending|admitted|complete)\Z')


def summarize(client: Redis, *, limit: int = 500) -> dict:
    """Approximate inspection: Redis SCAN is not a point-in-time snapshot."""
    counts = dict(pending=0, in_doubt=0, complete=0, malformed=0, expired_during_scan=0)
    seen = set()
    capped = False
    cursor = 0
    for _ in range(64):
        cursor, keys = client.scan(cursor=cursor, match=_PREFIX + '*', count=64)
        new = list(dict.fromkeys(k for k in keys if k not in seen))
        remaining = limit - len(seen)
        if len(new) > remaining:
            new = new[:remaining]
            capped = True
        if new:
            seen.update(new)
            for value in client.mget(new):
                if value is None:
                    counts['expired_during_scan'] += 1
                    continue
                match = _PHASE.fullmatch(value)
                phase = match[1] if match else 'malformed'
                counts['in_doubt' if phase == 'admitted' else phase] += 1
        if capped or not cursor:
            break
    else:
        capped = True
    return {'counts': counts, 'partial': capped, 'snapshot': False}


def main() -> int:
    url = os.environ.get('PILOT_RECEIPT_REDIS_URL', '').strip()
    try:
        if not url:
            raise ValueError
        with Redis.from_url(url, decode_responses=True, socket_connect_timeout=1, socket_timeout=1) as client:
            report = summarize(client)
    except (RedisError, ValueError):
        print(json.dumps({'error': 'dedicated pilot receipt store unavailable'}))
        return 2
    print(json.dumps(report, sort_keys=True))
    return int(report['partial'] or any(report['counts'][k] for k in ('pending', 'in_doubt', 'malformed', 'expired_during_scan')))


if __name__ == '__main__':
    raise SystemExit(main())
