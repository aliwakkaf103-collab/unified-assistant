import json

import pytest

from app import telegram_channel as telegram, telegram_pilot_pg as ledger
from app.deps import ApiError


@pytest.fixture
def cfg(monkeypatch):
    for key, value in {
        "A30_PILOT_TELEGRAM_OWNER_ID": "101", "A30_PILOT_TELEGRAM_TENANT_SLUG": "isolated-pilot",
        "A30_PILOT_RECEIPT_KEY": "a" * 64, "TELEGRAM_BOT_TOKEN": "102:test-fixture",
        "A30_PILOT_RECEIPT_STORE": "postgres", "A30_PILOT_RECEIPT_MODE": "active",
    }.items():
        monkeypatch.setenv(key, value)
    return {"update_id": 1, "message": {"chat": {"id": 101, "type": "private"},
                                        "from": {"id": 101, "is_bot": False}, "text": "synthetic"}}


def test_owner_gate_before_database(monkeypatch, cfg):
    def no_db(*_, **__):
        pytest.fail("denied event touched database")
    monkeypatch.setattr(ledger, "db_session", no_db)
    assert ledger.transition(cfg, "other-pilot", "receive") == "invalid"
    cfg["message"]["chat"]["type"] = "group"
    assert ledger.transition(cfg, "isolated-pilot", "receive") == "invalid"
    cfg["message"]["chat"]["type"] = "private"
    cfg["message"]["from"]["id"] = 999
    assert ledger.transition(cfg, "isolated-pilot", "receive") == "invalid"
    cfg["message"]["from"]["id"] = 101
    cfg["message"]["forward_origin"] = {}
    assert ledger.transition(cfg, "isolated-pilot", "receive") == "invalid"
    monkeypatch.delenv("A30_PILOT_RECEIPT_KEY")
    with pytest.raises(ApiError, match="Pilot update store is unavailable"):
        ledger.transition(cfg, "isolated-pilot", "receive")


def test_commit_uncertain_never_dispatches(monkeypatch, cfg):
    called = []
    def transition(update, slug, operation):
        called.append(operation)
        if operation == "receive":
            return "pending"
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot update store is unavailable")
    monkeypatch.setattr(ledger, "transition", transition)
    monkeypatch.setattr(telegram, "process_update", lambda *_: pytest.fail("ambiguous admission was dispatched"))
    with pytest.raises(ApiError) as err:
        telegram._handle_pilot_update(cfg, "isolated-pilot", None)
    assert err.value.status_code == 503 and called == ["receive", "start"]


def test_backend_switch_fails_closed(monkeypatch, cfg):
    monkeypatch.setenv("A30_PILOT_RECEIPT_STORE", "unexpected")
    with pytest.raises(ApiError) as err:
        telegram._pilot_transition(cfg, "isolated-pilot", "receive")
    assert err.value.status_code == 503


def test_database_error_does_not_expose_content(monkeypatch, cfg):
    def unavailable(*_, **__):
        raise RuntimeError(json.dumps(cfg))
    monkeypatch.setattr(ledger, "db_session", unavailable)
    with pytest.raises(ApiError) as err:
        ledger.transition(cfg, "isolated-pilot", "receive")
    assert err.value.status_code == 503
    assert "synthetic" not in str(err.value)
