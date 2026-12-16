"""B047: pure-helper tests for scripts/neon_cu_daily_log.py (no network)."""
from __future__ import annotations

import csv
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT_DIR / "scripts"))

from neon_cu_daily_log import FIELDS, append_row, summarize  # noqa: E402


def test_summarize_sums_active_time_and_estimates_cu_hours() -> None:
    endpoints = {
        "endpoints": [
            {"active_time_seconds": 3600, "autoscaling_limit_max_cu": 0.25},
            {"active_time_seconds": 7200, "autoscaling_limit_max_cu": 0.5},
        ]
    }
    branches = {"branches": [{"written_data_bytes": 1000, "data_transfer_bytes": 500}]}
    row = summarize(endpoints, branches)
    assert row["endpoints"] == 2
    assert row["active_time_seconds_total"] == 10800
    # 3600s*0.25CU + 7200s*0.5CU = 0.25 + 1.0 CU-h
    assert row["cu_hours_estimate"] == 1.25
    assert row["written_data_bytes_total"] == 1000
    assert row["data_transfer_bytes_total"] == 500


def test_summarize_tolerates_missing_fields() -> None:
    row = summarize({"endpoints": [{}]}, {"branches": []})
    assert row["endpoints"] == 1
    assert row["active_time_seconds_total"] == 0
    assert row["cu_hours_estimate"] == 0
    assert row["written_data_bytes_total"] == 0


def test_append_row_writes_header_once(tmp_path) -> None:
    log = tmp_path / "cu.csv"
    row = {"date": "2026-12-05", "endpoints": 1, "active_time_seconds_total": 0,
           "cu_hours_estimate": 0, "written_data_bytes_total": 0, "data_transfer_bytes_total": 0}
    append_row(log, row)
    append_row(log, row)
    with log.open(newline="", encoding="utf-8") as fh:
        rows = list(csv.reader(fh))
    assert rows[0] == FIELDS
    assert len(rows) == 3
