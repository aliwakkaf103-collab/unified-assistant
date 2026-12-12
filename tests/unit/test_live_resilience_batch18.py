import sys
import time
from pathlib import Path
from unittest import mock

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT_DIR / _pkg))

import httpx  # noqa: E402

from app import live_tools  # noqa: E402


def _ok(data):
    r = mock.Mock()
    r.status_code = 200
    r.content = b"{}"
    r.json.return_value = data
    r.raise_for_status.return_value = None
    return r


def setup_function(_f):
    live_tools._CACHE.clear()


def test_retry_once_on_timeout():
    with mock.patch.object(live_tools.httpx, "get", side_effect=[httpx.ReadTimeout("x"), _ok({"a": 1})]) as g, mock.patch.object(live_tools.time, "sleep"):
        assert live_tools._get("https://example.org/retry1", {}) == {"a": 1}
    assert g.call_count == 2


def test_retry_on_5xx_then_ok():
    bad = mock.Mock()
    bad.status_code = 503
    bad.request = httpx.Request("GET", "https://example.org/x")
    with mock.patch.object(live_tools.httpx, "get", side_effect=[bad, _ok({"b": 2})]) as g, mock.patch.object(live_tools.time, "sleep"):
        assert live_tools._get("https://example.org/retry2", {}) == {"b": 2}
    assert g.call_count == 2


def test_two_failures_give_honest_error():
    with mock.patch.object(live_tools.httpx, "get", side_effect=httpx.ReadTimeout("x")), mock.patch.object(live_tools.time, "sleep"):
        try:
            live_tools._get("https://example.org/retry3", {})
        except ValueError as e:
            assert str(e) == live_tools._UNAVAILABLE
        else:
            raise AssertionError("expected ValueError")


def test_cache_evicts_oldest_not_everything():
    live_tools._CACHE.clear()
    now = time.time()
    for i in range(100):
        live_tools._CACHE[f"k{i}"] = (now - 100 + i, i)
    with mock.patch.object(live_tools.httpx, "get", return_value=_ok({"z": 1})):
        live_tools._get("https://example.org/evict", {})
    assert len(live_tools._CACHE) == 81
    assert "k0" not in live_tools._CACHE and "k99" in live_tools._CACHE
