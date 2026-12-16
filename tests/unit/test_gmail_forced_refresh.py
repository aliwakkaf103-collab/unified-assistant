import os, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    sys.path.insert(0, str(ROOT / pkg))
os.environ.setdefault("APP_ENV", "development")


def test_forced_refresh_retry_after_401(monkeypatch):
    import app.services.transactional_mail as tm

    sent = []

    def fake_send(token, message):
        sent.append(token)
        return token == "fresh"

    monkeypatch.setattr(tm, "_send_via_gmail_api", fake_send)
    monkeypatch.setattr(tm, "check_mail_rate_guard", lambda *a, **k: None)
    monkeypatch.setattr(tm, "send_with_retry", lambda fn, **k: fn())
    monkeypatch.setattr(tm, "_gmail_connection_token", lambda conn, force_refresh=False: "fresh" if force_refresh else "stale")
    monkeypatch.setattr(tm, "owner_gmail_token", lambda force_refresh=False: None)
    channel = tm._send_with_channels(
        object(), recipient="a@example.test", kind="register_code",
        build_message=lambda sender: tm.build_plain_message(sender, "a@example.test", "s", "b"),
        strict=True, log_context="x",
    )
    assert channel == "gmail"
    assert sent == ["stale", "fresh"]
