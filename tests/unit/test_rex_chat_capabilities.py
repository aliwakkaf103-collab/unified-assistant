"""Offline acceptance tests for the shared private Rex chat; no host or worker startup."""
from types import SimpleNamespace
from unittest.mock import Mock
from uuid import uuid4

import pytest
from fastapi import FastAPI, Request
from fastapi.testclient import TestClient

from app import conversations_api as chat
from app import embedded_worker, tasks_api, telegram_channel as tg, unified_brief, unified_reminders
from app.db import db_session, init_db
from app.deps import get_current_context
from domain import Role, TenantContext
from pilot_web_scope import PilotWebScope

WRITING_REPLY = "The note said, ‘remind me tomorrow’."


@pytest.fixture
def private_pilot(monkeypatch):
    for key, value in {
        "A30_REX_PRIVATE_CHAT_ONLY": "1",
        "A30_TEXT_ONLY_PILOT": "true",
        "A30_WORKER_DISABLED": "true",
        "A30_EMBEDDED_WORKER": "false",
        "A30_PUBLIC_PROVIDER_LOOKUPS": "false",
    }.items():
        monkeypatch.setenv(key, value)


def _protected_app():
    app = FastAPI()
    app.add_middleware(PilotWebScope)
    return app


@pytest.fixture
def shared_chat(private_pilot, monkeypatch, tmp_path):
    url = f"sqlite:///{tmp_path / 'rex-capabilities.db'}"
    monkeypatch.setenv("APP_ENV", "test")
    monkeypatch.setenv("DATABASE_URL", url)
    init_db(url)
    tenant, user, project, conversation = (str(uuid4()) for _ in range(4))
    stamp = "2026-01-01T00:00:00Z"
    with db_session(url) as conn:
        conn.execute("INSERT INTO tenants(id,slug,name,created_at,updated_at) VALUES (?,'rex-capabilities','Fixture',?,?)", (tenant, stamp, stamp))
        conn.execute("INSERT INTO users(id,email,display_name,password_hash,access_tier,created_at,updated_at) VALUES (?,'chat@example.invalid','Fixture','inert','super_admin',?,?)", (user, stamp, stamp))
        conn.execute("INSERT INTO tenant_memberships(id,tenant_id,user_id,role,status,created_at) VALUES ('m',?,?,'owner','active',?)", (tenant, user, stamp))
        conn.execute("INSERT INTO projects(id,tenant_id,owner_id,key,name,created_at,updated_at) VALUES (?,?,?,'fixture','Fixture',?,?)", (project, tenant, user, stamp, stamp))
        conn.execute("INSERT INTO conversations(id,tenant_id,project_id,title,created_by,created_at,updated_at) VALUES (?,?,?,'Fixture',?,?,?)", (conversation, tenant, project, user, stamp, stamp))
        conn.execute("INSERT INTO telegram_links(id,tenant_id,user_id,chat_id,conversation_id,created_at) VALUES ('link',?,?,'7',?,?)", (tenant, user, conversation, stamp))

    forbidden = []
    for module, name in (
        (tg, "_try_phone"), (tg, "_maybe_send_voice"),
        (chat.gmail_draft_chat, "action_intent"), (chat.gmail_draft_chat, "prepare_chat_preview"),
        (chat.public_browser_fixture, "applies"), (chat.public_browser_fixture, "reply"),
        (unified_brief, "try_answer"), (unified_reminders, "try_answer"),
    ):
        blocked = Mock(name=name, side_effect=AssertionError(f"Unexpected call: {name}"))
        monkeypatch.setattr(module, name, blocked)
        forbidden.append(blocked)
    monkeypatch.setattr(tg, "send_typing", Mock())
    monkeypatch.setattr(chat, "_smalltalk", None)
    monkeypatch.setattr(chat, "_get_chat_router", lambda: object())
    monkeypatch.setattr(chat.answer_quality, "build_grounding", lambda *args, **kwargs: ([], []))
    monkeypatch.setattr(chat, "maybe_autotitle", lambda *args: None)
    monkeypatch.setattr(chat, "_extract_memory_candidates", lambda *args: [])
    generate = Mock(return_value=(SimpleNamespace(content=WRITING_REPLY), None, None))
    monkeypatch.setattr(chat, "tracked_generate", generate)

    app = _protected_app()
    chat.register_conversations(app)
    app.dependency_overrides[get_current_context] = lambda: TenantContext(tenant, user, Role.OWNER, "request", "trace", "super_admin")
    path = f"/api/v1/conversations/{conversation}/messages"
    with TestClient(app) as client:
        yield SimpleNamespace(client=client, path=path, tenant=tenant, user=user, generate=generate)
    for call in forbidden:
        call.assert_not_called()


def _send_and_read_back(fixture, surface, text, expected):
    if surface == "web":
        response = fixture.client.post(fixture.path, json={"content": text})
        assert response.status_code == 202, response.text
        data = response.json()["data"]
        assert (data["status"], data["reply_status"], data["reply_content"]) == ("accepted", "sent", expected)
    else:
        request = Request({"type": "http", "method": "POST", "path": "/", "headers": []})
        send = Mock()
        link = {"id": "link", "user_id": fixture.user}
        assert tg._chat(request, fixture.tenant, "7", link, text, send) == "replied"
        send.assert_called_once_with("7", expected)
    history = fixture.client.get(fixture.path)
    assert history.status_code == 200, history.text
    assert [(row["sender_type"], row["content"]) for row in history.json()["data"]["items"]] == [
        ("user", text), ("agent", expected),
    ]


@pytest.mark.parametrize("surface", ["web", "telegram"])
def test_permitted_writing_reaches_shared_chat(shared_chat, surface):
    text = "Write a sentence that includes ‘remind me tomorrow’."
    _send_and_read_back(shared_chat, surface, text, WRITING_REPLY)
    shared_chat.generate.assert_called_once()
    assert shared_chat.generate.call_args.kwargs["messages"][-1].content == text


@pytest.mark.parametrize("surface", ["web", "telegram"])
@pytest.mark.parametrize(("text", "notice"), [
    ("What can you do?", "This pilot supports text chat only, without tools, alerts, or live search."),
    ("شو قدراتك؟", "هالنسخة للمحادثة النصّية فقط، بدون أدوات أو تنبيهات أو بحث مباشر."),
])
def test_capabilities_are_shown_without_a_model(shared_chat, surface, text, notice):
    _send_and_read_back(shared_chat, surface, text, notice)
    shared_chat.generate.assert_not_called()


@pytest.mark.parametrize("surface", ["web", "telegram"])
@pytest.mark.parametrize(("text", "notice"), [
    ("Remind me tomorrow at 9 to water the plant", "Reminders aren't enabled in this pilot. I didn't save a reminder or schedule an alert."),
    ("Schedule a daily brief", "Daily briefs aren't available in this pilot. I didn't change any subscription or schedule."),
])
def test_worker_off_chat_does_not_schedule(shared_chat, surface, text, notice):
    assert not embedded_worker.enabled()
    _send_and_read_back(shared_chat, surface, text, notice)
    shared_chat.generate.assert_not_called()
    with db_session(tenant_id=shared_chat.tenant) as conn:
        for table in ("user_reminders", "user_briefs", "tasks"):
            row = conn.execute(f"SELECT COUNT(*) AS n FROM {table} WHERE tenant_id = ?", (shared_chat.tenant,)).fetchone()
            assert row["n"] == 0, table


@pytest.mark.parametrize(("path", "payload"), [
    ("/api/v1/tasks", {"title": "Organize synthetic notes"}),
    ("/api/v1/tasks/plan", {"prompt": "Organize synthetic notes", "auto_create_task": True}),
])
def test_planner_writes_are_denied_before_route_dispatch(private_pilot, path, payload):
    app = _protected_app()
    tasks_api.register_tasks(app)
    auth = Mock(side_effect=AssertionError("Blocked route reached auth or handler"))

    def fixture_auth():
        return auth()

    app.dependency_overrides[get_current_context] = fixture_auth
    with TestClient(app) as client:
        response = client.post(path, json={"project_id": str(uuid4()), **payload})
    assert response.status_code == 403, response.text
    assert response.json()["error"]["code"] == "PILOT_CHAT_ONLY"
    auth.assert_not_called()
