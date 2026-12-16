import os, sys, importlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT / pkg))
os.environ.setdefault("APP_ENV", "development")


def test_never_raises_on_failure(monkeypatch):
    import worker.main as wm
    import app.services.gmail_token_maintenance as g

    def boom(*a, **k):
        raise RuntimeError("db down")

    monkeypatch.setattr(g, "run_gmail_token_maintenance", boom)
    assert wm.run_gmail_maintenance_safely() is None


def test_returns_stats(monkeypatch):
    import worker.main as wm
    import app.services.gmail_token_maintenance as g

    monkeypatch.setattr(g, "run_gmail_token_maintenance", lambda: {"checked": 1, "refreshed": 1})
    assert wm.run_gmail_maintenance_safely() == {"checked": 1, "refreshed": 1}
