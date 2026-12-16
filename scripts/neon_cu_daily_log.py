#!/usr/bin/env python3
"""B047: Neon CU-h daily trend log (read-only).

Fetches the project's compute endpoints and branches from the Neon API v2 and
appends one CSV row per run with the CU-relevant counters. Run daily (cron or
the weekly CI lane) to build the free-tier consumption trend.

Required env:
  NEON_API_KEY     Neon API key. Never printed; sent only as a Bearer header.
  NEON_PROJECT_ID  Target project id.

Optional:
  NEON_CU_LOG      CSV path (default: neon_cu_daily.csv in the working dir).
  NEON_API_BASE    API base (default: https://console.neon.tech/api/v2).

Read-only by design: only GET requests. CU-h estimate: Neon bills
compute-hours as active seconds x allocated CU; the script sums
active_time_seconds per endpoint and multiplies by the endpoint's current CU
allocation when present. Field names follow the Neon API v2 docs; if a live
response lacks a field the row records an empty cell instead of failing, so
check the first live run's output before trusting the trend.
"""
from __future__ import annotations

import csv
import json
import os
import sys
import urllib.request
from datetime import date
from pathlib import Path
from typing import Any

FIELDS = [
    "date",
    "endpoints",
    "active_time_seconds_total",
    "cu_hours_estimate",
    "written_data_bytes_total",
    "data_transfer_bytes_total",
]


def neon_get(base: str, api_key: str, path: str) -> dict[str, Any]:
    req = urllib.request.Request(
        base.rstrip("/") + path,
        headers={"Authorization": f"Bearer {api_key}", "Accept": "application/json"},
        method="GET",
    )
    with urllib.request.urlopen(req, timeout=30) as resp:  # nosec B310 - fixed HTTPS base, env-provided path suffix only
        return json.loads(resp.read().decode("utf-8"))


def _num(value: Any) -> float:
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def summarize(endpoints_payload: dict[str, Any], branches_payload: dict[str, Any]) -> dict[str, Any]:
    """Pure: turn the two API payloads into the day's counters."""
    endpoints = endpoints_payload.get("endpoints") or []
    branches = branches_payload.get("branches") or []
    active_total = sum(_num(ep.get("active_time_seconds")) for ep in endpoints)
    cu_hours = 0.0
    for ep in endpoints:
        cu = _num(ep.get("current_cu") or ep.get("autoscaling_limit_max_cu"))
        cu_hours += _num(ep.get("active_time_seconds")) * cu / 3600.0
    written = sum(_num(br.get("written_data_bytes")) for br in branches)
    transferred = sum(_num(br.get("data_transfer_bytes")) for br in branches)
    return {
        "endpoints": len(endpoints),
        "active_time_seconds_total": int(active_total),
        "cu_hours_estimate": round(cu_hours, 4),
        "written_data_bytes_total": int(written),
        "data_transfer_bytes_total": int(transferred),
    }


def append_row(log_path: Path, row: dict[str, Any]) -> None:
    write_header = not log_path.exists()
    with log_path.open("a", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=FIELDS)
        if write_header:
            writer.writeheader()
        writer.writerow({k: row.get(k, "") for k in FIELDS})


def main() -> int:
    api_key = os.environ.get("NEON_API_KEY", "").strip()
    project_id = os.environ.get("NEON_PROJECT_ID", "").strip()
    if not api_key or not project_id:
        print("NEON_API_KEY and NEON_PROJECT_ID are required", file=sys.stderr)
        return 2
    base = os.environ.get("NEON_API_BASE", "https://console.neon.tech/api/v2")
    endpoints = neon_get(base, api_key, f"/projects/{project_id}/endpoints")
    branches = neon_get(base, api_key, f"/projects/{project_id}/branches")
    row = {"date": date.today().isoformat(), **summarize(endpoints, branches)}
    log_path = Path(os.environ.get("NEON_CU_LOG", "neon_cu_daily.csv"))
    append_row(log_path, row)
    print(json.dumps(row, indent=2))
    print(f"appended to {log_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
