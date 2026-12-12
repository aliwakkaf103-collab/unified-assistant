from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_background_reload_failure_does_not_paint_banner():
    s = (SRC / "App.tsx").read_text()
    assert "loadedOnceRef" in s and "manualReloadRef" in s
    # only a first load of something, or the user's own Retry, surfaces an error
    assert "(firstTime || manual) && firstError === null" in s


def test_reads_retry_once_writes_never():
    s = (SRC / "api/client.ts").read_text()
    assert 'method === "GET" || method === "HEAD" ? 2 : 1' in s
