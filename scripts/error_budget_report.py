#!/usr/bin/env python3
"""H04 Structured error budget report.

Input: JSON lines of probe results, one per line: {"ts": "...", "ok": true, "latency_ms": 120}
(e.g. appended by the uptime workflow or coldstart probe). Output: availability,
error budget for an SLO (default 99.0%), burn, and a verdict, as JSON.

  python scripts/error_budget_report.py results.jsonl [--slo 99.0]
"""

from __future__ import annotations

import json
import sys
from typing import Iterable


def parse_lines(lines: Iterable[str]) -> list[dict]:
    out = []
    for line in lines:
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(rec, dict) and "ok" in rec:
            out.append(rec)
    return out


def report(records: list[dict], slo_pct: float = 99.0) -> dict:
    total = len(records)
    if total == 0:
        return {"total": 0, "verdict": "no-data"}
    failed = sum(1 for r in records if not r["ok"])
    availability = 100.0 * (total - failed) / total
    allowed_failures = total * (100.0 - slo_pct) / 100.0
    burn = failed / allowed_failures if allowed_failures else (0.0 if failed == 0 else float("inf"))
    lat = sorted(float(r["latency_ms"]) for r in records if r.get("ok") and r.get("latency_ms") is not None)
    p95 = lat[min(len(lat) - 1, int(0.95 * len(lat)))] if lat else None
    verdict = "ok" if burn < 0.5 else "warning" if burn < 1.0 else "budget-exhausted"
    return {
        "total": total,
        "failed": failed,
        "availability_pct": round(availability, 3),
        "slo_pct": slo_pct,
        "allowed_failures": round(allowed_failures, 2),
        "budget_burn": None if burn == float("inf") else round(burn, 3),
        "p95_latency_ms": p95,
        "verdict": verdict,
    }


def main(argv: list[str]) -> int:
    slo = 99.0
    paths: list[str] = []
    it = iter(argv)
    for a in it:
        if a == "--slo":
            slo = float(next(it))
        else:
            paths.append(a)
    src = open(paths[0], encoding="utf-8") if paths else sys.stdin
    print(json.dumps(report(parse_lines(src), slo), indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
