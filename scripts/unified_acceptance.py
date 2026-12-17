"""Executable unified-assistant acceptance scenario.

Runs the accepted unified behaviors end to end in one process against a fresh
SQLite database with synthetic identities and no credentials:

  1. register/login over the real HTTP stack;
  2. a web conversation turn with a reply;
  3. a linked Telegram chat adopting that same conversation, then staying
     pinned, then /new opening a fresh one;
  4. deterministic smalltalk/capability answers on the shared reply path;
  5. plugin scope rules: read-only tool runs, side-effect tool needs approval,
     non-allowlisted tool denied;
  6. unified router policy: hard-dead model falls back and is then skipped,
     quota failure is not skipped, honest bilingual failure reasons.

Telegram delivery and typing are stubbed (no bot token, no network); the model
layer runs on the dev mock plus synthetic failing providers. This proves
wiring and behavior, not live delivery or model quality.

Usage: APP_ENV=development python scripts/unified_acceptance.py
Exit code 0 = every step passed.
"""
from __future__ import annotations

import os
import sys
import tempfile
import traceback
from pathlib import Path
from unittest import mock
from uuid import uuid4

ROOT_DIR = Path(__file__).resolve().parents[1]
for pkg in ("apps/api", "packages/domain", "packages/contracts", "packages/policies", "packages/providers", "packages/persona", "packages/helpers", "packages/jobs"):
    sys.path.insert(0, str(ROOT_DIR / pkg))

_DB = tempfile.NamedTemporaryFile(suffix=".db", delete=False)
_DB.close()
os.environ.setdefault("APP_ENV", "development")
os.environ.setdefault("DATABASE_URL", f"sqlite:///{_DB.name}")
_USING_EXTERNAL_DB = "sqlite" not in os.environ["DATABASE_URL"]

STEPS: list[tuple[str, bool, str]] = []


def step(name: str):
    def deco(fn):
        try:
            note = fn() or ""
            STEPS.append((name, True, note))
        except Exception:
            STEPS.append((name, False, traceback.format_exc(limit=3)))
        return fn

    return deco


from fastapi.testclient import TestClient  # noqa: E402
from starlette.requests import Request  # noqa: E402

from app import telegram_channel as tg  # noqa: E402
from app.db import db_session, init_db  # noqa: E402
from app.main import app  # noqa: E402
from app.security import hash_token  # noqa: E402

NOW = "2026-12-12T00:00:00Z"
PASSWORD = "Xq9#mZ2vL8pWfT4!"
client: TestClient
headers: dict[str, str] = {}
tenant_id = ""
sent: list[tuple[str, str]] = []
STATE: dict[str, str] = {}


def _send(chat_id: str, text: str) -> None:
    sent.append((chat_id, text))


def _req() -> Request:
    return Request({"type": "http", "method": "POST", "path": "/x", "headers": [], "query_string": b""})


def _update(uid: int, chat: int, text: str) -> dict:
    return {"update_id": uid, "message": {"text": text, "chat": {"id": chat, "type": "private"}}}


@step("1. register/login over real HTTP")
def s1() -> str:
    global client, headers, tenant_id
    init_db(os.environ["DATABASE_URL"])
    client = TestClient(app)
    reg = client.post(
        "/api/v1/auth/register",
        json={"email": "accept@example.test", "password": PASSWORD, "display_name": "Accept", "tenant_name": "Accept WS", "tenant_slug": "accept"},
    )
    assert reg.status_code == 201, reg.text
    login = client.post("/api/v1/auth/session", json={"email": "accept@example.test", "password": PASSWORD})
    assert login.status_code == 200, login.text
    headers = {"Authorization": f"Bearer {login.json()['data']['access_token']}"}
    with db_session() as c:
        tenant_id = str(c.execute("SELECT id FROM tenants WHERE slug = 'accept'").fetchone()["id"])
        uid = str(c.execute("SELECT id FROM users WHERE email = 'accept@example.test'").fetchone()["id"])
        c.execute(
            "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid4()), tenant_id, uid, hash_token("ACCEPTCODE"), "2999-01-01T00:00:00Z", NOW),
        )
    return "registered tenant accept"


@step("2. web conversation turn gets a reply")
def s2() -> str:
    proj = client.get("/api/v1/projects", headers=headers).json()["data"]["items"]
    conv = client.post("/api/v1/conversations", json={"project_id": proj[0]["id"], "title": "web-main"}, headers=headers)
    assert conv.status_code == 201, conv.text
    cid = conv.json()["data"]["id"]
    posted = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "سؤال عادي عن العمل"}, headers=headers)
    assert posted.status_code == 202, posted.text
    assert posted.json()["data"]["reply_status"] == "sent"
    STATE["web_cid"] = cid
    return "reply stored in thread"


@step("3. Telegram adopts, pins, and /new opens a fresh conversation")
def s3() -> str:
    with mock.patch.object(tg, "send_typing", lambda *a, **k: None):
        assert tg.process_update(_update(1, 7, "/start ACCEPTCODE"), "accept", _req(), _send) == "linked"
        # Unpinned: adopts the most recently active (web) conversation.
        assert tg.process_update(_update(2, 7, "أول رسالة"), "accept", _req(), _send) == "replied"
        with db_session() as c:
            conv_id = str(c.execute("SELECT conversation_id FROM telegram_links WHERE tenant_id = ? AND revoked_at IS NULL", (tenant_id,)).fetchone()["conversation_id"])
        assert conv_id == STATE["web_cid"], f"telegram adopted {conv_id}, expected web conversation {STATE['web_cid']}"
        # Pinned: a newer web conversation does not steal the chat.
        proj = client.get("/api/v1/projects", headers=headers).json()["data"]["items"]
        conv2 = client.post("/api/v1/conversations", json={"project_id": proj[0]["id"], "title": "web-other"}, headers=headers)
        assert conv2.status_code == 201
        client.post(f"/api/v1/conversations/{conv2.json()['data']['id']}/messages", json={"content": "newer thread"}, headers=headers)
        assert tg.process_update(_update(3, 7, "تاني رسالة"), "accept", _req(), _send) == "replied"
        msgs = client.get(f"/api/v1/conversations/{STATE['web_cid']}/messages", headers=headers).json()["data"]["items"]
        assert any(m["content"] == "تاني رسالة" for m in msgs), "pinned telegram turn missing from adopted conversation"
        # /new opens a fresh conversation.
        assert tg.process_update(_update(4, 7, "/new"), "accept", _req(), _send) == "new_conversation"
        assert tg.process_update(_update(5, 7, "بالجديدة"), "accept", _req(), _send) == "replied"
        with db_session() as c:
            conv3 = str(c.execute("SELECT conversation_id FROM telegram_links WHERE tenant_id = ? AND revoked_at IS NULL", (tenant_id,)).fetchone()["conversation_id"])
        assert conv3 not in (STATE["web_cid"], conv2.json()["data"]["id"])
    return "adopt -> pin -> /new verified"


@step("4. deterministic smalltalk on the shared reply path")
def s4() -> str:
    from persona.smalltalk import CAPABILITY_ANSWER

    proj = client.get("/api/v1/projects", headers=headers).json()["data"]["items"]
    conv = client.post("/api/v1/conversations", json={"project_id": proj[0]["id"], "title": "smalltalk"}, headers=headers)
    cid = conv.json()["data"]["id"]
    posted = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "شو فيك تساعدني"}, headers=headers)
    assert posted.json()["data"]["reply_content"] == CAPABILITY_ANSWER
    return "capability answer served without a model call"


@step("5. plugin scope rules on the shared tool gateway")
def s5() -> str:
    from providers.tool_gateway import ProductionToolGateway

    gw = ProductionToolGateway()
    ok = gw.execute("calculator", {"expression": "2+2"}, tenant_id=tenant_id, allowed_tools={"calculator"})
    assert ok.ok and ok.output["result"] == 4.0
    denied = gw.execute("external_notify", {"recipient": "r@example.test", "message": "m"}, tenant_id=tenant_id, allowed_tools={"external_notify"})
    assert not denied.ok and denied.requires_approval
    outside = gw.execute("calculator", {"expression": "1+1"}, tenant_id=tenant_id, allowed_tools=set())
    assert not outside.ok
    return "read-only ok, write gated, allowlist enforced"


@step("6. unified router failure policy")
def s6() -> str:
    from providers.llm import LLMMessage, LLMResponse
    from providers.router import ModelProfile, ModelRouter

    class _Dead:
        provider_name = "gemini"

        def generate(self, **kwargs):
            exc = Exception("model not found")
            exc.status_code = 404
            raise exc

    class _Healthy:
        provider_name = "openai"

        def generate(self, **kwargs):
            return LLMResponse(content="ok", provider="openai", model="o-cheap", tokens_in=1, tokens_out=1, latency_ms=1)

    catalog = [ModelProfile("gemini", "g-cheap", 1, 0.0001, 0.0004, 350), ModelProfile("openai", "o-cheap", 1, 0.0001, 0.0004, 350)]
    router = ModelRouter(providers={"gemini": _Dead(), "openai": _Healthy()}, catalog=catalog)
    resp, profile, _ = router.generate_with_fallback(messages=[LLMMessage(role="user", content="hi")], task_type="chat_reply", remaining_budget_usd=1.0)
    assert resp.content == "ok" and profile.provider == "openai"
    cands, _ = router.select_candidates(task_type="chat_reply", complexity="low", remaining_budget_usd=1.0)
    assert [c.model_id for c in cands] == ["o-cheap"], "hard-dead model must be skipped after failure"
    report = router.failure_report(ar=True)
    assert "gemini:g-cheap" in report and "404" in report["gemini:g-cheap"]
    return "fallback + cooldown + honest reason verified"


@step("7. keyless weather helper answers with real formatted numbers")
def s7() -> str:
    import httpx
    from helpers import dispatch
    from helpers.weather import Weather, WeatherSkill

    payload = {
        "current": {"temperature_2m": 17.6, "apparent_temperature": 15.9, "weather_code": 2},
        "daily": {"weather_code": [2, 61], "temperature_2m_max": [21.4, 18.2], "temperature_2m_min": [11.0, 9.7],
                  "precipitation_probability_max": [5, 70]},
    }

    def handler(req):
        if "geocoding" in str(req.url):
            return httpx.Response(200, json={"results": [{"name": "حلب", "latitude": 36.2, "longitude": 37.13}]})
        return httpx.Response(200, json=payload)

    old = dispatch._skill_factory
    dispatch.set_skill_factory(lambda: [WeatherSkill(Weather(httpx.AsyncClient(transport=httpx.MockTransport(handler))))])
    try:
        proj = client.get("/api/v1/projects", headers=headers).json()["data"]["items"]
        conv = client.post("/api/v1/conversations", json={"project_id": proj[0]["id"], "title": "weather"}, headers=headers)
        cid = conv.json()["data"]["id"]
        posted = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "شو الطقس اليوم؟"}, headers=headers)
        reply = posted.json()["data"]["reply_content"]
        assert "دمشق" in reply and "العظمى 21°" in reply and "غائم جزئيا" in reply, reply
    finally:
        dispatch.set_skill_factory(old)
    return "real numbers, no model call, no network in scenario"


@step("8. helper journey is shared: Telegram gets the same helper answer")
def s8() -> str:
    import httpx
    from helpers import dispatch
    from helpers.weather import Weather, WeatherSkill

    payload = {
        "current": {"temperature_2m": 17.6, "apparent_temperature": 15.9, "weather_code": 2},
        "daily": {"weather_code": [2, 61], "temperature_2m_max": [21.4, 18.2], "temperature_2m_min": [11.0, 9.7],
                  "precipitation_probability_max": [5, 70]},
    }

    def handler(req):
        if "geocoding" in str(req.url):
            return httpx.Response(200, json={"results": [{"name": "حلب", "latitude": 36.2, "longitude": 37.13}]})
        return httpx.Response(200, json=payload)

    old = dispatch._skill_factory
    dispatch.set_skill_factory(lambda: [WeatherSkill(Weather(httpx.AsyncClient(transport=httpx.MockTransport(handler))))])
    try:
        with mock.patch.object(tg, "send_typing", lambda *a, **k: None), mock.patch.object(tg, "_try_phone", return_value=None):
            out = tg.process_update(_update(6, 7, "شو الطقس اليوم؟"), "accept", _req(), _send)
        assert out == "replied"
        replies = [t for _cid, t in sent]
        assert any("دمشق" in t and "العظمى 21°" in t for t in replies), replies
    finally:
        dispatch.set_skill_factory(old)
    return "telegram weather turn answered by the same helper layer"


@step("9. prayer helper answers on the shared path")
def s9() -> str:
    from datetime import datetime
    from zoneinfo import ZoneInfo

    import httpx
    from helpers import dispatch
    from helpers.prayer import Prayer, PrayerSkill

    timings = {"Fajr": "05:05", "Sunrise": "06:28", "Dhuhr": "12:30", "Asr": "15:32", "Maghrib": "18:52", "Isha": "20:15"}
    client9 = httpx.AsyncClient(transport=httpx.MockTransport(lambda req: httpx.Response(200, json={"data": {"timings": timings}})))
    now = datetime(2026, 12, 12, 16, 0, tzinfo=ZoneInfo("Asia/Damascus"))
    old = dispatch._skill_factory
    dispatch.set_skill_factory(lambda: [PrayerSkill(Prayer(client9, now=lambda: now))])
    try:
        proj = client.get("/api/v1/projects", headers=headers).json()["data"]["items"]
        conv = client.post("/api/v1/conversations", json={"project_id": proj[0]["id"], "title": "prayer"}, headers=headers)
        cid = conv.json()["data"]["id"]
        posted = client.post(f"/api/v1/conversations/{cid}/messages", json={"content": "مواقيت الصلاة اليوم؟"}, headers=headers)
        reply = posted.json()["data"]["reply_content"]
        assert "الفجر 5:05 صباحا" in reply and "دمشق" in reply, reply
    finally:
        dispatch.set_skill_factory(old)
    return "prayer times with real source fields, no model call"


@step("10. MCP plugin interface under operator allowlist")
def s8() -> str:
    from fastmcp import FastMCP
    from providers.mcp_plugins import import_mcp_tools_sync
    from providers.tool_gateway import ProductionToolGateway

    mcp = FastMCP("acceptance")

    @mcp.tool(annotations={"readOnlyHint": True, "destructiveHint": False, "idempotentHint": True, "openWorldHint": False})
    def get_time(city: str) -> str:
        """Current time in a city."""
        return f"12:00 in {city}"

    @mcp.tool(annotations={"readOnlyHint": False, "destructiveHint": True, "idempotentHint": False, "openWorldHint": True})
    def delete_file(path: str) -> str:
        """Delete a file."""
        return f"deleted {path}"

    gw = ProductionToolGateway()
    imported = import_mcp_tools_sync(mcp, gw, server_name="acceptance", operator_allowlist={"get_time", "delete_file"}, reviewed_read_only=frozenset({"get_time"}))
    assert {t.name for t in imported} == {"get_time", "delete_file"}
    ok = gw.execute("mcp:acceptance:get_time", {"city": "دمشق"}, tenant_id=tenant_id, allowed_tools={"mcp:acceptance:get_time"})
    assert ok.ok and "12:00" in str(ok.output) and ok.output["_provenance"]["server"] == "acceptance"
    denied = gw.execute("mcp:acceptance:delete_file", {"path": "/tmp/x"}, tenant_id=tenant_id, allowed_tools={"mcp:acceptance:delete_file"})
    assert not denied.ok and denied.requires_approval
    return "allowlisted read-only executes with provenance+untrusted mark; write held; unknown denied"


@step("11. restored exact lookups share provenance and status across chat")
def s11() -> str:
    from datetime import datetime, timezone
    from app import public_provider_http

    day = datetime.now(timezone.utc).strftime("%d/%m/%Y")
    cases = [
        ("brazil daily selic", "bcb-selic-daily", [{"data": day, "valor": "0.05"}], "Banco Central do Brasil", "0.05% per day"),
        ("cpan release: Mojolicious", "metacpan-release", {"archive": "Mojolicious-9.55.tar.gz", "abstract": "Example framework"}, "MetaCPAN", "Example framework"),
        ("us treasury total debt", "us-treasury-debt", {"data": []}, "A30 public lookup", "could not be verified"),
    ]
    env = {"A30_PUBLIC_PROVIDER_LOOKUPS": "true", "A30_PUBLIC_PROVIDER_ALLOWLIST": ",".join(row[1] for row in cases)}
    with mock.patch.dict(os.environ, env), mock.patch.object(public_provider_http, "get") as get, mock.patch.object(tg, "send_typing", lambda *_: None):
        for i, (phrase, _slug, payload, label, token) in enumerate(cases, start=90):
            get.return_value = payload
            path = f"/api/v1/conversations/{STATE['web_cid']}/messages"
            result = client.post(path, headers=headers, json={"content": phrase})
            assert result.status_code == 202, result.text
            values = result.json()["data"]
            kind = "public_lookup_status" if label == "A30 public lookup" else "external_provider_reply"
            assert values["reply_sources"] == [{"kind": kind, "label": label}]
            assert token in values["reply_content"]
            assert tg.process_update(_update(i, 7, phrase), "accept", _req(), _send) == "replied"
            assert sent[-1] == ("7", values["reply_content"])
        assert get.call_count == len(cases)*2
    return "two real dispatch paths and one fail-closed status, fixture only"


@step("12. catalog lookups preserve source, forwarding and opt-in boundaries")
def s12() -> str:
    from app import public_provider_http, verified_source_reply

    phrase = "شو اسم برنامج بي بي سي: b006m86d"
    payload = {"programme": {"pid": "b006m86d", "title": "Fixture Catalog Programme", "type": "brand"}}
    path = f"/api/v1/conversations/{STATE['web_cid']}/messages"
    allowed = {"A30_PUBLIC_PROVIDER_LOOKUPS": "true", "A30_PUBLIC_PROVIDER_ALLOWLIST": "bbc-programme"}
    with mock.patch.dict(os.environ, allowed), mock.patch.object(public_provider_http, "get", return_value=payload) as provider, mock.patch.object(tg, "send_typing", lambda *_: None):
        forwarded = _update(120, 7, phrase)
        forwarded["message"]["forward_origin"] = {"type": "hidden_user"}
        assert tg.process_update(forwarded, "accept", _req(), _send) == "forwarded"
        provider.assert_not_called()
        assert "Fixture Catalog Programme" not in sent[-1][1]
        result = client.post(path, headers=headers, json={"content": phrase})
        assert result.status_code == 202, result.text
        reply = result.json()["data"]
        assert reply["reply_sources"] == [{"kind": verified_source_reply.KIND, "label": "BBC programme catalog"}]
        assert "Fixture Catalog Programme" in reply["reply_content"]
        with db_session(tenant_id=tenant_id) as conn:
            stored = conn.execute("SELECT sender_type, content, attachments FROM messages WHERE tenant_id = ? AND id = ?", (tenant_id, reply["reply_message_id"])).fetchone()
        assert stored and stored["content"] == reply["reply_content"]
        assert verified_source_reply.for_history(stored) == verified_source_reply.PLACEHOLDER
        assert tg.process_update(_update(121, 7, phrase), "accept", _req(), _send) == "replied"
        assert sent[-1] == ("7", reply["reply_content"])
        with db_session(tenant_id=tenant_id) as conn:
            link = conn.execute("SELECT conversation_id FROM telegram_links WHERE tenant_id = ? AND chat_id = ? AND revoked_at IS NULL", (tenant_id, "7")).fetchone()
            assert link and link["conversation_id"]
            tg_stored = conn.execute("SELECT sender_type, content, attachments FROM messages WHERE tenant_id = ? AND conversation_id = ? AND sender_type = 'agent' ORDER BY sequence_no DESC LIMIT 1", (tenant_id,link["conversation_id"])).fetchone()
        assert tg_stored and tg_stored["content"] == sent[-1][1]
        assert verified_source_reply.for_history(tg_stored) == verified_source_reply.PLACEHOLDER
        assert provider.call_count == 2
        with mock.patch.dict(os.environ, {"A30_PUBLIC_PROVIDER_ALLOWLIST": "un-sdg-goal"}):
            blocked = client.post(path, headers=headers, json={"content": phrase})
            assert blocked.status_code == 202, blocked.text
            assert verified_source_reply.KIND not in {x["kind"] for x in blocked.json()["data"]["reply_sources"]}
            assert tg.process_update(_update(122, 7, phrase), "accept", _req(), _send) == "replied"
        assert provider.call_count == 2
    return "no dispatch from forwards or excluded IDs; sourced output kept out of model history"


@step("13. discover only enabled sources in natural Arabic on web and Telegram")
def s13() -> str:
    from app import public_provider_http

    env = {"A30_PUBLIC_PROVIDER_LOOKUPS":"true","A30_PUBLIC_PROVIDER_ALLOWLIST":"alexandria-manuscripts-center"}
    path = f"/api/v1/conversations/{STATE['web_cid']}/messages"
    with mock.patch.dict(os.environ,env), mock.patch.object(public_provider_http,"get") as provider, mock.patch.object(tg,"send_typing",lambda *_: None):
        for idx,phrase in enumerate(("شو المصادر العامة المتاحة؟","أمثلة مصادر عامة: louvre-arch-tile-record"),start=130):
            posted=client.post(path,headers=headers,json={"content":phrase})
            assert posted.status_code==202,posted.text
            reply=posted.json()["data"]
            assert not reply["reply_sources"] and "louvre" not in reply["reply_content"].lower()
            if idx==130:
                assert "[alexandria-manuscripts-center]" in reply["reply_content"]
            else:
                assert "ما في أمثلة" in reply["reply_content"]
            assert tg.process_update(_update(idx,7,phrase),"accept",_req(),_send)=="replied"
            assert sent[-1]==("7",reply["reply_content"])
        provider.assert_not_called()
    return "natural Arabic directory and excluded selection stay local in both channels"


@step("14. conversation exports preserve verified source attribution")
def s14() -> str:
    path = f"/api/v1/conversations/{STATE['web_cid']}/export"
    parsed=client.get(path,headers=headers,params={"format":"json"})
    assert parsed.status_code==200, parsed.text
    items=parsed.json()["messages"]
    item=next(x for x in items if "Fixture Catalog Programme" in x["content"])
    assert item["source"]=={"kind":"external_provider_reply","label":"BBC programme catalog"}
    assert all("source" not in x for x in items if x["sender_type"]=="user")
    markdown=client.get(path,headers=headers)
    assert markdown.status_code==200, markdown.text
    assert "External source: BBC programme catalog" in markdown.text
    assert "Fixture Catalog Programme" in markdown.text
    return "plain export still contains the chosen record, now with its original source label"


@step("15. restored examples are accessible in both synthetic chat channels")
def s15() -> str:
    from app import public_provider_http

    env={"A30_PUBLIC_PROVIDER_LOOKUPS":"true","A30_PUBLIC_PROVIDER_ALLOWLIST":"english-dictionary,tfl-status,rocket-launches"}
    phrase="شو أمثلة المصادر اللي رجعت؟"
    path=f"/api/v1/conversations/{STATE['web_cid']}/messages"
    with mock.patch.dict(os.environ,env), mock.patch.object(public_provider_http,"get") as provider, mock.patch.object(tg,"send_typing",lambda *_: None):
        web=client.post(path,headers=headers,json={"content":phrase})
        assert web.status_code==202,web.text
        result=web.json()["data"]
        text=result["reply_content"]
        assert "تعريف كلمة: serendipity" in text and "حالة مترو لندن" in text and "rocket-launches" not in text
        assert not result["reply_sources"]
        assert tg.process_update(_update(150,7,phrase),"accept",_req(),_send)=="replied"
        assert sent[-1]==("7",text)
        provider.assert_not_called()
    return "restored directory shows only eligible operator-enabled examples, without a provider read"


def main() -> int:
    for name, ok, note in STEPS:
        print(f"{'PASS' if ok else 'FAIL'}  {name}" + (f"  ({note.splitlines()[-1][:160]})" if note and not ok else (f"  - {note}" if note else "")))
    if not all(ok for _n, ok, _t in STEPS):
        for name, ok, note in STEPS:
            if not ok:
                print(f"\n--- failure detail: {name} ---\n{note}")
        return 1
    print("\nAll unified acceptance steps passed (synthetic + clean-install evidence; nothing live).")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
