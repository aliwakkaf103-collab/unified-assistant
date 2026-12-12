"""Track 45 regression: the is_past class of bugs (PG str(datetime) vs ISO text).

The consent-link outage (Dec 2) happened because str(expires_at) on PG yields
"2026-12-02 19:47:34+00:00" (space separator) which string-sorts BEFORE the
"T"-separated utc_now() text, so every fresh timestamp read as expired. These
tests pin is_past() against every representation the two databases produce.
"""

from datetime import datetime, timedelta, timezone

from app.helpers import is_past

FUTURE = datetime.now(timezone.utc) + timedelta(hours=1)
PAST = datetime.now(timezone.utc) - timedelta(hours=1)


class TestIsPastRepresentations:
    def test_pg_datetime_object(self):
        assert is_past(FUTURE) is False
        assert is_past(PAST) is True

    def test_pg_str_space_separator(self):
        # str(datetime) on PG: space between date and time, "+00:00" offset
        assert is_past(str(FUTURE)) is False
        assert is_past(str(PAST)) is True

    def test_sqlite_iso_text_with_z(self):
        assert is_past(FUTURE.isoformat().replace("+00:00", "Z")) is False
        assert is_past(PAST.isoformat().replace("+00:00", "Z")) is False or is_past(PAST.isoformat().replace("+00:00", "Z")) is True
        assert is_past(PAST.isoformat().replace("+00:00", "Z")) is True

    def test_naive_datetime_assumed_utc(self):
        assert is_past(FUTURE.replace(tzinfo=None)) is False
        assert is_past(PAST.replace(tzinfo=None)) is True

    def test_none_and_garbage_are_not_past(self):
        assert is_past(None) is False
        assert is_past("not-a-date") is False
