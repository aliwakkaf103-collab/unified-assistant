"""Subscriber usage chart must bucket costs by the viewer's local calendar day.

The chart previously derived bucket keys with `toISOString().slice(0, 10)`
(UTC days) on both the bucket boundaries and the record timestamps. For any
subscriber outside UTC, costs made in the first local hours of a day landed
under the previous day on the chart.
"""

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CHART = ROOT / "apps" / "web" / "src" / "subscriber" / "SubscriberUsageChart.tsx"


def _daily_block(src: str) -> str:
    m = re.search(r"const daily = useMemo\(\(\) => \{(?P<body>.*?)\n  \}, \[records\]\);", src, re.S)
    assert m, "daily useMemo block not found"
    return m.group("body")


def test_buckets_use_local_calendar_days_not_utc():
    src = CHART.read_text(encoding="utf-8")
    body = _daily_block(src)
    assert "toISOString()" not in body, "bucket keys must not be derived from UTC ISO strings"
    # Local calendar-day arithmetic (component-wise), which is also DST-safe.
    assert "getFullYear()" in body and "getMonth()" in body and "getDate()" in body


def test_records_parsed_as_dates_not_raw_string_slices():
    src = CHART.read_text(encoding="utf-8")
    body = _daily_block(src)
    assert 'slice(0, 10)' not in body, "record day must come from a parsed Date, not a raw string slice"
    assert "new Date(String(r.created_at" in body
    assert "Number.isNaN(ts.getTime())" in body, "unparseable timestamps must be skipped, not silently bucketed"
