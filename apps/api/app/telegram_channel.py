"""M9 Telegram channel: talk to A30 from a private Telegram chat linked to one account.

Flow: a signed-in user asks for a one-time link code, sends `/start CODE` to the bot, and the server binds that
Telegram chat id to the user. Linked chats go through the same chat path as the web (`_post_message`), so
permissions, usage accounting and retention are identical. Unlinked chats get one fixed refusal and nothing is stored.

The webhook checks the secret header (constant time) before it reads the body. Normally it acknowledges accepted updates with HTTP 200 so
Telegram does not retry; an opted-in pilot returns 503 if its claim store is down. The tenant comes from the webhook URL (`/webhook/{tenant_slug}`), set once with setWebhook.
Plain HTTPS to the Bot API, no library. Tokens come from TELEGRAM_BOT_TOKEN and TELEGRAM_WEBHOOK_SECRET only.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import re
import os
import secrets
import urllib.request
from collections import OrderedDict
from enum import Enum
from typing import Any, Callable
from uuid import uuid4

from fastapi import Depends, Request
from pydantic import BaseModel
from starlette.concurrency import run_in_threadpool

from app.config import text_only_pilot
from app import rex_pilot_limits
from app.db import db_session
from app.deps import ApiError, require_perm
from app.envelope import ok_response
from app.helpers import is_past, record_audit_event, utc_after, utc_now
from app.observability import log_event
from app.rate_limit import auth_rate_limiter
from app.security import hash_token
from domain import Role, TenantContext

CODE_TTL_SECONDS = 600
CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
SECRET_HEADER = "x-telegram-bot-api-secret-token"
MAX_TEXT = 4000
REFUSAL_TEXT = "This chat is not linked to an A30 account. Create a link code in the A30 app, then send /start CODE here."
LINK_OK_TEXT = "Linked. You can talk to A30 here now."
LINK_BAD_TEXT = "That code is invalid, expired or already used."
BUSY_TEXT = "Too many attempts. Try again in a few minutes."
NO_PROJECT_TEXT = "Your account has no project yet. Open the A30 app once, then try again."
NEW_CONV_TEXT = "New conversation started. Your next message opens it. / محادثة جديدة: رسالتك الجاية بتفتحها."

Sender = Callable[[str, str], object]
_seen_updates: "OrderedDict[str, None]" = OrderedDict()


class LinkCodeOut(BaseModel):
    code: str
    expires_in_seconds: int


def register_telegram(app) -> None:
    app.post("/api/v1/channels/telegram/link-code", status_code=201, summary="Create a one-time Telegram link code", tags=["Channels"])(_link_code)
    app.get("/api/v1/channels/telegram/link", summary="Is a Telegram chat linked", tags=["Channels"])(_status)
    app.delete("/api/v1/channels/telegram/link", summary="Unlink Telegram", tags=["Channels"])(_unlink)
    app.post("/api/v1/channels/telegram/webhook/{tenant_slug}", summary="Telegram webhook (secret header required)", tags=["Channels"])(_webhook)


def _bot_token() -> str:
    return os.getenv("TELEGRAM_BOT_TOKEN", "").strip()


def _secret() -> str:
    return os.getenv("TELEGRAM_WEBHOOK_SECRET", "").strip()


def send_telegram_voice(chat_id: str, ogg_bytes: bytes) -> bool:
    """Bot API sendVoice (OGG/Opus bytes). Returns False silently without a token;
    never logs the token. The actual HTTP send is isolated so tests can stub it."""
    token = _bot_token()
    if not token:
        return False
    return _send_voice_part(token, chat_id, ogg_bytes)


def _send_voice_part(token: str, chat_id: str, ogg_bytes: bytes) -> bool:
    import httpx

    try:
        resp = httpx.post(
            f"https://api.telegram.org/bot{token}/sendVoice",
            data={"chat_id": chat_id},
            files={"voice": ("voice.ogg", ogg_bytes, "audio/ogg")},
            timeout=30.0,
        )
        return resp.status_code == 200
    except Exception:
        return False


def _maybe_send_voice(chat_id: str, request_text: str, reply: str, *, user_sent_voice: bool = False, synthesize=None) -> bool:
    """Voice reply path (ported Korona rules): explicit voice ask or voice-in with a
    short link-free answer gets a voice note; exact-use items (links, IDs, long
    numbers) always ride as text. TTS runs through the injected synthesizer
    (voice.voice.Voice in production); any failure leaves the text reply only."""
    if text_only_pilot():
        return False

    from voice.voice import exact_items, should_speak, speakable, voice_ask

    asked, _rest, _read = voice_ask(request_text or "")
    # Voice intent: explicit ask, or the user sent voice themselves. Long or
    # link-bearing answers stay text (a model-based summary is a later slice).
    if not should_speak(reply, asked or user_sent_voice):
        return False
    if synthesize is None:
        synthesize = _default_synthesize
    try:
        audio = synthesize(speakable(reply))
    except Exception:
        audio = None
    if not audio:
        return False
    if not send_telegram_voice(chat_id, audio):
        return False
    exact = exact_items(reply)
    if exact:
        send_telegram_message(chat_id, exact)
    return True


def _default_synthesize(text: str) -> bytes | None:
    """Production TTS through the ported Voice class (env-configured keys/data dir)."""
    import asyncio
    import os

    from voice.voice import Voice

    data_dir = os.getenv("VOICE_DATA_DIR", "data/voice")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    stt_model = os.getenv("STT_MODEL", "gemini-3.5-flash")
    audio = asyncio.run(Voice(data_dir, api_key, stt_model).synthesize(text))
    if not audio:
        return None
    return audio


class TelegramDelivery(Enum):
    DELIVERED = "delivered"
    REJECTED = "rejected"  # no part acknowledged; a definite local or Telegram rejection
    UNCERTAIN = "uncertain"  # timeout, unclear reply, or some parts already sent


def send_telegram_message(chat_id: str, text: str, *, review_button: tuple[str,str] | None = None) -> TelegramDelivery:
    """Report acknowledgement without retrying an ambiguous or partial delivery."""
    token = _bot_token()
    if not token or not text.strip():
        return TelegramDelivery.REJECTED
    parts = split_message(text)
    if review_button and (len(parts) != 1 or len(text.encode('utf-16-le')) > MAX_TEXT * 2):
        return TelegramDelivery.REJECTED  # Never attach approval to a clipped or split preview.
    for i, part in enumerate(parts):
        result = _send_part(token, chat_id, part, review_button=review_button) if review_button else _send_part(token, chat_id, part)
        if result is not TelegramDelivery.DELIVERED:
            return TelegramDelivery.UNCERTAIN if i else result
    return TelegramDelivery.DELIVERED


def deliver_scheduled_message(conn, tenant_id: str, user_id: str, kind: str, title: str, text: str) -> None:
    """Send once to a linked bot chat, otherwise file the full content in-app."""
    from jobs.delivery import DeliveryUncertain

    from app.db import utc_now

    link = conn.execute(
        "SELECT chat_id FROM telegram_links WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL ORDER BY created_at DESC LIMIT 1",
        (tenant_id, user_id),
    ).fetchone()
    result = send_telegram_message(str(link["chat_id"]), text) if link else TelegramDelivery.REJECTED
    if result is TelegramDelivery.DELIVERED:
        return
    if result is TelegramDelivery.UNCERTAIN:
        log_event("telegram.scheduled_ack_unknown", notification_type=kind)
    try:
        conn.execute(
            "INSERT INTO notifications (id, tenant_id, user_id, notification_type, title, body, payload, created_at) VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
            (str(uuid4()), tenant_id, user_id, kind, title, text, "{}", utc_now()),
        )
        conn.commit()
    except Exception:
        if result is TelegramDelivery.UNCERTAIN:
            raise DeliveryUncertain("Telegram acknowledgement unknown and in-app fallback failed") from None
        raise


_AR_NORM = str.maketrans("أإآى", "اايي")
_SUPER = re.compile(
    r"(?:\b(?:tallest|shortest|richest|poorest|biggest|largest|smallest|oldest|youngest|fastest|slowest|strongest|baldest|ugliest|most famous|highest|deepest|longest|heaviest|cheapest|lightest)\b"
    r"|(?:^|\s)و?(?:ال)?(?:اطول|اقصر|اغني|افقر|اكبر|اصغر|اقدم|اسرع|ابطا|اصلع|اجلح|انزع|اقوي|اجمل|اقبح|اشهر|اعلي|اعمق|اثقل|اغلي|ارخص|اخف)(?:\s|$))", re.I)
_QWORD = re.compile(r"(^|\s)(?:مين|من|شو|ما|ماهو|ماهي|وين|اين|كم|هل|who|what|which|where|how)(?:\s|$)|(?:في|ب)العالم|\bin the world\b|\bever\b|\?|؟", re.I)


def wants_lookup(text: str) -> bool:
    """A superlative or record question (tallest man, richest country, who is the baldest): answer it with a web search, not chitchat."""
    t = (text or "").translate(_AR_NORM)
    return bool(_SUPER.search(t) and _QWORD.search(t))


_TOOL_LINE = re.compile(r"^[a-z]+\.[a-z_]+: ", re.M)
_REQUIRED = re.compile(r"^(?:[a-z]+\.[a-z_]+: )?(\w+) is required$", re.M)


_AR_FALLBACKS: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"I searched but found no reliable results for '(.*?)'\. Try different key words\.[^\n]*"), r"بحثت وما لقيت نتائج موثوقة عن '\1'. جرب كلمات تانية."),
    (re.compile(r"No Wikipedia result for '(.*?)'\.[^\n]*"), r"ما لقيت نتيجة عن '\1'. بدور بويكيبيديا بس، مو بكل الإنترنت."),
    (re.compile(r"I couldn't reach the live source right now, try again in a minute\."), "ما قدرت أوصل للمصدر هلق، جرب بعد دقيقة."),
    (re.compile(r"I'm searching too fast, wait a minute and ask again\."), "عم أبحث بسرعة كتير، استنى دقيقة واسألني مرة تانية."),
    (re.compile(r"I couldn't find a place called '(.*?)'"), r"ما لقيت مكان اسمه '\1'"),
    (re.compile(r"I have no rate for (\w+) to (\w+)"), r"ما عندي سعر صرف من \1 إلى \2"),
    (re.compile(r"I couldn't find a price for '(.*?)' in (\w+)"), r"ما لقيت سعر '\1' بـ \2"),
    (re.compile(r"I couldn't get prayer times for (.*)"), r"ما قدرت أجيب مواقيت الصلاة لـ \1"),
    (re.compile(r"I have no public holiday data for (\w+)"), r"ما عندي بيانات العطل الرسمية لـ \1"),
    (re.compile(r"I found no Wikipedia page called '(.*?)', try web\.search"), r"ما لقيت صفحة ويكيبيديا باسم '\1'"),
    (re.compile(r"use 3-letter currency codes like USD and EUR"), "استعمل رمز العملة من 3 حروف مثل USD و EUR"),
    (re.compile(r"amount must be a (?:positive )?number"), "المبلغ لازم يكون رقم صحيح"),
    (re.compile(r"days must be 1 to 7"), "عدد الأيام لازم يكون بين 1 و 7"),
    (re.compile(r"year must be between 1975 and 2075"), "السنة لازم تكون بين 1975 و 2075"),
    (re.compile(r"No more public holidays listed for (\w+) this year[^\n]*"), r"ما في عطل رسمية تانية مدرجة لـ \1 هالسنة"),
    (re.compile(r"use a coin id like bitcoin and a currency like usd"), "استعمل اسم عملة رقمية مثل bitcoin وعملة مثل usd"),
    (re.compile(r"use a 2-letter country code like US or DE"), "استعمل رمز دولة من حرفين مثل US أو DE"),
    (re.compile(r"that number is not valid"), "الرقم غير صالح"),
    # batch 22: failure lines of the b21 everyday tools.
    (re.compile(r"kind must be instant, dry or fresh"), "نوع الخميرة لازم يكون فورية أو ناشفة أو طازجة"),
    (re.compile(r"unit must be c, f or gas"), "وحدة الحرارة لازم تكون مئوية أو فهرنهايت أو غاز مارك"),
    (re.compile(r"score must be win, draw or loss"), "النتيجة لازم تكون فوز أو تعادل أو خسارة"),
    (re.compile(r"use a note like a4 or c#3"), "استعمل اسم نوتة مثل a4 أو c#3"),
    (re.compile(r"kind must be white or brown"), "نوع الرز لازم يكون أبيض أو أسمر"),
    (re.compile(r"kind must be dog or cat"), "النوع لازم يكون كلب أو قط"),
    (re.compile(r"use 6-digit hex colors like ff8800"), "استعمل ألوان هكس من 6 خانات مثل ff8800"),
    (re.compile(r"circumference out of the usual ring range"), "المحيط برّا مجال مقاسات الخواتم المعتاد"),
    (re.compile(r"months must be 480 or less"), "عدد الأشهر لازم يكون 480 أو أقل"),
    (re.compile(r"percent must be 0-100"), "النسبة لازم تكون بين 0 و 100"),
    (re.compile(r"unknown unit; known: [^\n]*"), "وحدة غير معروفة"),
    (re.compile(r"cannot convert (\S+) to (\S+)"), r"ما بقدر حوّل من \1 لـ \2"),
    # batch 26: failure lines of the b25 everyday tools.
    (re.compile(r"karat must be one of 8, 9, 10, 14, 18, 21, 22, 24"), "العيار لازم يكون واحد من 8 أو 9 أو 10 أو 14 أو 18 أو 21 أو 22 أو 24"),
    (re.compile(r"items must list watts, like 150,60,800"), "عدّد الواطات هيك: 150,60,800"),
    (re.compile(r"kind must be one of chicken, beef, steak, lamb, fish, pork, mince, kebab"), "النوع لازم يكون دجاج أو لحم بقر أو ستيك أو خروف أو سمك أو لحم خنزير أو لحم مفروم أو كباب"),
    (re.compile(r"shape must be round or square"), "الشكل لازم يكون دائري أو مربع"),
    (re.compile(r"country not in the table"), "الدولة مو موجودة بالجدول"),
    (re.compile(r"use 5 fields: minute hour day-of-month month day-of-week"), "استعمل 5 حقول: دقيقة ساعة يوم بالشهر شهر يوم بالأسبوع"),
    (re.compile(r"bad cron (?:field|step|range)[^\n]*"), "حقل كرون غير صالح"),
    (re.compile(r"cron field [^\n]* out of range[^\n]*"), "حقل كرون برّا المجال"),
    (re.compile(r"no run found in the next year; check the fields"), "ما لقيت موعد بالسنة الجاية، تحقق من الحقول"),
    (re.compile(r"date must be in the future"), "التاريخ لازم يكون بالمستقبل"),
    (re.compile(r"lmp must not be in the future"), "تاريخ آخر دورة ما بيصير بالمستقبل"),
    (re.compile(r"lmp must be within the last 44 weeks"), "تاريخ آخر دورة لازم يكون ضمن آخر 44 أسبوع"),
    (re.compile(r"offsets must be between -14 and \+14"), "الفروقات لازم تكون بين -14 و +14"),
    (re.compile(r"use 1-12 dice with 2-100 sides"), "استعمل 1-12 نرد بـ 2-100 وجه"),
    (re.compile(r"since must not be in the future"), "تاريخ البداية ما بيصير بالمستقبل"),
]


def localize_reply(reply: str, ar: bool) -> str:
    """Arabic in, Arabic out: the live-tool fallback sentences are translated when the owner wrote in Arabic."""
    if not ar or not reply:
        return reply
    for pat, repl in _AR_FALLBACKS:
        reply = pat.sub(repl, reply)
    return reply


def humanize_tool_errors(reply: str, ar: bool = False) -> str:
    """No raw tool names or argument errors in a reply: 'web.search: query is required' becomes one plain sentence."""
    if not reply:
        return reply
    reply = _REQUIRED.sub(lambda m: _t(ar, f"I need a bit more detail ({m.group(1)}). Tell me again with more words.", f"بدي تفصيل أكتر ({m.group(1)}). قلي مرة تانية بكلام أوضح."), reply)
    return localize_reply(_TOOL_LINE.sub("", reply), ar)


def fill_missing_query(calls: list[dict[str, Any]], text: str) -> list[dict[str, Any]]:
    """Shared implementation lives in brain (batch 18, item 405); kept here as a thin alias for the existing call sites."""
    from app import brain as _brain

    return _brain.fill_missing_query(calls, text)


def live_command(cmd: str, rest: str) -> str | None:
    """Model-free live-data slash commands (/search /weather /fx /prayer /news): no model quota, one predictable answer."""
    from app import answer_tools

    rest = (rest or "").strip()
    if cmd == "/search":
        return answer_tools.run("web.search", {"query": rest}) if rest else "Usage: /search your question"
    if cmd == "/news":
        from app import live_tools

        try:
            return live_tools.news_headlines({"topic": rest})
        except ValueError as exc:
            return str(exc)
    if cmd == "/weather":
        return answer_tools.run("weather.now", {"place": rest}) if rest else "Usage: /weather city"
    if cmd == "/fx":
        w = rest.replace(",", "").split()
        try:
            if len(w) == 3:
                return answer_tools.run("fx.rate", {"from": w[1], "to": w[2], "amount": float(w[0])})
            if len(w) == 2:
                return answer_tools.run("fx.rate", {"from": w[0], "to": w[1]})
        except ValueError:
            pass
        return "Usage: /fx 100 USD EUR"
    if cmd == "/prayer":
        w = rest.split(None, 1)
        return answer_tools.run("prayer.times", {"city": w[0], "country": w[1]}) if len(w) == 2 else "Usage: /prayer city country"
    return None


def send_typing(chat_id: str) -> None:
    """Best-effort 'typing...' indicator while a slow answer is prepared. Never raises, never blocks longer than 3 s."""
    token = _bot_token()
    if not token:
        return
    try:
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendChatAction", data=json.dumps({"chat_id": chat_id, "action": "typing"}).encode(),
                                     headers={"Content-Type": "application/json"}, method="POST")
        urllib.request.urlopen(req, timeout=3).read(256)  # noqa: S310  # nosec B310 - fixed https host
    except Exception as exc:  # noqa: BLE001
        log_event("telegram.typing_failed", error_type=type(exc).__name__)


def _send_part(token: str, chat_id: str, part: str, sleep=None, *, review_button: tuple[str,str] | None = None) -> TelegramDelivery:
    """Retry only an explicit 429, once, and never sooner than Retry-After."""
    import math
    import time
    import urllib.error

    sleep = sleep or time.sleep
    payload: dict[str, Any] = {"chat_id": chat_id, "text": part, "link_preview_options": {"is_disabled": True}}
    if review_button:
        label, callback = review_button
        payload["reply_markup"] = {"inline_keyboard": [[{"text": label, "callback_data": callback}]]}
    data = json.dumps(payload).encode()
    for attempt in (0, 1):
        req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data, headers={"Content-Type": "application/json"}, method="POST")
        try:
            with urllib.request.urlopen(req, timeout=10) as response:  # noqa: S310  # nosec B310 - fixed HTTPS host
                body = json.loads(response.read(65536))
            if body.get("ok") is True and isinstance(body.get("result"), dict) and type(body["result"].get("message_id")) is int:
                return TelegramDelivery.DELIVERED
            log_event("telegram.send_uncertain", error_type="missing_acknowledgement")
            return TelegramDelivery.UNCERTAIN
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt == 0:
                try:
                    wait = float(json.loads(exc.read(2048))["parameters"]["retry_after"])
                except (KeyError, ValueError, TypeError, OSError):
                    wait = math.inf
                if 0 < wait <= 5:
                    sleep(wait)
                    continue
            log_event("telegram.send_failed", error_type="HTTPError", status=exc.code)
            return TelegramDelivery.REJECTED if exc.code in {400, 401, 403, 404, 429} else TelegramDelivery.UNCERTAIN
        except Exception as exc:  # noqa: BLE001 - no automatic resend after an uncertain network result
            log_event("telegram.send_uncertain", error_type=type(exc).__name__)
            return TelegramDelivery.UNCERTAIN
    raise AssertionError("unreachable send result")


def split_message(text: str, limit: int = MAX_TEXT, max_parts: int = 5) -> list[str]:
    """Cut a long reply into Telegram-sized parts at line or word breaks instead of dropping the tail."""
    text = text or ""
    parts: list[str] = []
    while len(text) > limit and len(parts) < max_parts - 1:
        cut = text.rfind("\n", 0, limit)
        if cut < limit // 2:
            cut = text.rfind(" ", 0, limit)
        if cut < limit // 2:
            cut = limit
        parts.append(text[:cut].rstrip())
        text = text[cut:].lstrip()
    if len(text) > limit:
        text = text[: limit - 12].rstrip() + " ...(cut)"
    parts.append(text[:limit])
    return [p for p in parts if p] or [""]


def is_arabic(text: str) -> bool:
    """True when most letters in the text are Arabic, so replies can match the owner's language."""
    letters = [c for c in text if c.isalpha()]
    return bool(letters) and sum("\u0600" <= c <= "\u06ff" for c in letters) * 2 > len(letters)


def _t(ar: bool, en: str, ar_text: str) -> str:
    return ar_text if ar else en


def _new_code() -> str:
    return "".join(secrets.choice(CODE_ALPHABET) for _ in range(8))


def _link_code(request: Request, ctx: TenantContext = Depends(require_perm("conversation:write"))):
    code = _new_code()
    now = utc_now()
    with db_session(tenant_id=ctx.tenant_id) as conn:
        conn.execute("UPDATE telegram_link_codes SET used_at = ? WHERE tenant_id = ? AND user_id = ? AND used_at IS NULL", (now, ctx.tenant_id, ctx.user_id))
        conn.execute(
            "INSERT INTO telegram_link_codes (id, tenant_id, user_id, code_hash, expires_at, created_at) VALUES (?, ?, ?, ?, ?, ?)",
            (str(uuid4()), ctx.tenant_id, ctx.user_id, hash_token(code), utc_after(hours=0, seconds=CODE_TTL_SECONDS), now),
        )
        record_audit_event(conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="telegram.link_code_created", resource_type="channel", resource_id="telegram", outcome="success")
    return ok_response(request, {"code": code, "expires_in_seconds": CODE_TTL_SECONDS}, status_code=201)


def _status(request: Request, ctx: TenantContext = Depends(require_perm("conversation:read"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        row = conn.execute("SELECT created_at FROM telegram_links WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL", (ctx.tenant_id, ctx.user_id)).fetchone()
    return ok_response(request, {"linked": row is not None, "linked_at": None if row is None else str(row["created_at"])})


def _unlink(request: Request, ctx: TenantContext = Depends(require_perm("conversation:write"))):
    with db_session(tenant_id=ctx.tenant_id) as conn:
        res = conn.execute("UPDATE telegram_links SET revoked_at = ? WHERE tenant_id = ? AND user_id = ? AND revoked_at IS NULL", (utc_now(), ctx.tenant_id, ctx.user_id))
        record_audit_event(conn, tenant_id=ctx.tenant_id, actor_type="user", actor_id=ctx.user_id, action="telegram.unlinked", resource_type="channel", resource_id="telegram", outcome="success")
    return ok_response(request, {"unlinked": res.rowcount > 0})


def secret_ok(header_value: str | None) -> bool:
    expected = _secret()
    if not expected or not header_value:
        return False
    return hmac.compare_digest(header_value.encode(), expected.encode())


_PILOT_UPDATE_TTL_SECONDS = 48 * 60 * 60


def _pilot_transition(update: Any, tenant_slug: str, operation: str) -> str:
    """Store only a receipt digest and phase; retry needs the same authenticated body."""
    backend = os.getenv("A30_PILOT_RECEIPT_STORE", "redis").strip().lower()
    if rex_pilot_limits.private_chat_only() or backend == "postgres":
        from app.telegram_pilot_pg import transition
        return transition(update, tenant_slug, operation)
    if backend != "redis":
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot update store is unavailable")

    from redis import Redis
    from redis.exceptions import RedisError

    update_id = update.get("update_id") if isinstance(update, dict) else None
    if type(update_id) is not int or not 0 <= update_id <= (2**63 - 1):
        return "invalid"
    url = os.getenv("REDIS_URL", "").strip()
    if not url:
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot update store is unavailable")
    digest = hashlib.sha256(json.dumps([tenant_slug, update], sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    # pending: receipt stored and no handler admitted; admitted: handler may have acted;
    # complete: handler returned, not proof of an outbound Telegram acknowledgement.
    script = """
    local value = redis.call('GET', KEYS[1])
    local function store(phase)
      redis.call('SET', KEYS[1], ARGV[1] .. ':' .. phase, 'EX', ARGV[3])
      return phase
    end
    if not value then
      if ARGV[2] == 'receive' then return store('pending') end
      return 'missing'
    end
    if string.sub(value, 1, 65) ~= ARGV[1] .. ':' then return 'conflict' end
    local phase = string.sub(value, 66)
    if ARGV[2] == 'start' and phase == 'pending' then return store('admitted') end
    if ARGV[2] == 'finish' and phase == 'admitted' then return store('complete') end
    if phase == 'admitted' then return 'in_doubt' end
    return phase
    """
    try:
        with Redis.from_url(url, decode_responses=True, socket_timeout=1, socket_connect_timeout=1) as client:
            return client.eval(script, 1, f"unified-pilot:telegram:receipt:{update_id}", digest, operation, _PILOT_UPDATE_TTL_SECONDS)
    except (RedisError, ValueError):
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot update store is unavailable") from None


def _handle_pilot_update(update: Any, tenant_slug: str, request: Request) -> None:
    phase = _pilot_transition(update, tenant_slug, "receive")
    if phase in {"complete", "invalid"}:
        return
    if phase == "pending":
        phase = _pilot_transition(update, tenant_slug, "start")
    if phase == "complete":
        return
    if phase == "conflict":
        raise ApiError(409, "CONFLICT", "Pilot update does not match its recorded receipt")
    if phase != "admitted":
        log_event("telegram.pilot_turn_needs_reconciliation", receipt_phase=phase)
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot turn needs reconciliation")
    try:
        process_update(update, tenant_slug, request, send_telegram_message)
    except Exception as exc:
        log_event("telegram.pilot_turn_needs_reconciliation", error_type=type(exc).__name__)
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot turn needs reconciliation") from None
    if _pilot_transition(update, tenant_slug, "finish") != "complete":
        raise ApiError(503, "SERVICE_UNAVAILABLE", "Pilot turn needs reconciliation")


async def _webhook(request: Request, tenant_slug: str):
    if not secret_ok(request.headers.get(SECRET_HEADER)):
        raise ApiError(401, "UNAUTHENTICATED", "Invalid webhook secret")
    try:
        update = json.loads((await request.body())[:100_000] or b"{}")
    except ValueError:
        return ok_response(request, {"ok": True})
    if rex_pilot_limits.private_chat_only() or os.getenv("A30_PILOT_DURABLE_TELEGRAM", "").strip().lower() == "true":
        await run_in_threadpool(_handle_pilot_update, update, tenant_slug, request)
        return ok_response(request, {"ok": True})
    try:
        await run_in_threadpool(process_update, update, tenant_slug, request, send_telegram_message)
    except Exception as exc:  # noqa: BLE001 - Telegram must always get 200
        log_event("telegram.update_failed", error_type=type(exc).__name__)
    return ok_response(request, {"ok": True})


def _dedupe(update_id: Any) -> bool:
    """True when this update id was already handled (Telegram retries on slow answers)."""
    if update_id is None:
        return False
    key = str(update_id)
    if key in _seen_updates:
        return True
    _seen_updates[key] = None
    while len(_seen_updates) > 500:
        _seen_updates.popitem(last=False)
    return False


# Invisible characters can hide text from the owner while the model still reads it: strip them from every inbound message.
_INVISIBLE = re.compile("[\u200b-\u200f\u202a-\u202e\u2060-\u2064\u2066-\u2069\ufeff\u00ad\u180e]")
_CONTROL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean_inbound(text: str) -> str:
    return _CONTROL.sub("", _INVISIBLE.sub("", text)).strip()


def process_update(update: Any, tenant_slug: str, request: Request | None, send: Sender) -> str:
    """Handle one update. Returns a short outcome label (used by tests and logs, never user text)."""
    if not isinstance(update, dict):
        return "ignored"
    if rex_pilot_limits.private_chat_only():
        from app.telegram_pilot_pg import owner_allows

        if not owner_allows(update, tenant_slug):
            return "ignored"
    if isinstance(update.get("callback_query"),dict):
        if _dedupe(update.get("update_id")):
            return "ignored"
        return _review_callback(update["callback_query"],tenant_slug,request,send)
    msg = update.get("message")
    if isinstance(msg, dict) and not isinstance(msg.get("text"), str) and (msg.get("chat") or {}).get("type") == "private" and (msg.get("chat") or {}).get("id") is not None:
        # A forwarded voice note stays untrusted before any file download or transcription.
        if _is_forwarded(msg):
            if _dedupe(update.get("update_id")):
                return "ignored"
            return _forwarded(msg, tenant_slug, str(msg["chat"]["id"]), send)
        return _non_text({**msg, "update_id": update.get("update_id")}, tenant_slug, send, request)
    if not isinstance(msg, dict) or not isinstance(msg.get("text"), str):
        return "ignored"
    chat = msg.get("chat") or {}
    if chat.get("type") != "private" or chat.get("id") is None:
        return "ignored"
    chat_id = str(chat["id"])
    text = clean_inbound(msg["text"])
    if not text or _dedupe(update.get("update_id")):
        return "ignored"
    if _is_forwarded(msg):
        return _forwarded(msg, tenant_slug, chat_id, send)
    with db_session() as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = ? AND status = 'active'", (tenant_slug,)).fetchone()
    if not tenant:
        return "ignored"
    tenant_id = str(tenant["id"])
    if text.split()[0].split("@")[0].lower() in ("/start", "/link"):
        parts = text.split()
        if len(parts) == 1 and _is_linked(tenant_id, chat_id):
            send(chat_id, "This chat is already linked to your A30 account. Send /help to see what I can do. / هاد الشات مربوط بحسابك، ابعت /help.")
            return "already_linked"
        return _redeem(tenant_id, chat_id, parts[1] if len(parts) > 1 else "", send)
    with db_session(tenant_id=tenant_id) as conn:
        link = conn.execute(
            "SELECT id, user_id, conversation_id FROM telegram_links WHERE tenant_id = ? AND chat_id = ? AND revoked_at IS NULL", (tenant_id, chat_id)
        ).fetchone()
    if not link:
        send(chat_id, REFUSAL_TEXT)
        return "refused"
    sender = msg.get("from")
    draft_direct = (isinstance(sender,dict) and str(sender.get("id","")) == chat_id and sender.get("is_bot") is False
                    and not any(msg.get(key) is not None for key in ("sender_chat", "via_bot", "external_reply")))
    return _chat(request, tenant_id, chat_id, dict(link), text, send, draft_direct=draft_direct)



def _review_callback(callback: dict[str, Any], tenant_slug: str, request: Request | None, send: Sender) -> str:
    from app import gmail_draft_chat
    from app.gmail_draft_local_save import CALLBACK_PREFIX, explicit_local_save

    data, message, actor = callback.get("data"), callback.get("message"), callback.get("from")
    callback_id = callback.get("id")
    if (not isinstance(data,str) or not data.startswith(CALLBACK_PREFIX) or len(data) != len(CALLBACK_PREFIX) + 36
            or not isinstance(message,dict) or not isinstance(actor,dict) or not isinstance(callback_id,str)
            or not 0 < len(callback_id) <= 128 or _is_forwarded(message)):
        return "ignored"
    chat = message.get("chat")
    bot = message.get("from")
    markup = message.get("reply_markup")
    if (not isinstance(chat,dict) or chat.get("type") != "private" or type(chat.get("id")) is not int
            or actor.get("id") != chat["id"] or actor.get("is_bot") is not False
            or not isinstance(bot,dict) or bot.get("is_bot") is not True or not isinstance(message.get("text"),str)
            or not isinstance(markup,dict) or not isinstance(markup.get("inline_keyboard"),list)):
        return "ignored"
    buttons = [item for row in markup["inline_keyboard"] if isinstance(row,list) for item in row if isinstance(item,dict)]
    if len(buttons) != 1 or buttons[0].get("callback_data") != data:
        return "ignored"
    chat_id = str(chat["id"])
    with db_session() as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug=? AND status='active'",(tenant_slug,)).fetchone()
    if not tenant:
        return "ignored"
    tenant_id = str(tenant['id'])
    with db_session(tenant_id=tenant_id) as conn:
        link=conn.execute("""SELECT l.id,l.user_id,l.conversation_id,m.role FROM telegram_links l
            JOIN tenant_memberships m ON m.tenant_id=l.tenant_id AND m.user_id=l.user_id AND m.status='active'
            WHERE l.tenant_id=? AND l.chat_id=? AND l.revoked_at IS NULL""",(tenant_id,chat_id)).fetchone()
    if not link or not link['conversation_id']:
        return "ignored"
    ctx=TenantContext(tenant_id=tenant_id,user_id=str(link['user_id']),role=Role(link['role']),
                      correlation_id=str(uuid4()),trace_id=str(uuid4()))
    fixture=gmail_draft_chat.configured_fixture(request,ctx)
    if not fixture or type(fixture.telegram_bot_id) is not int or bot.get('id') != fixture.telegram_bot_id:
        return "ignored"
    # Acknowledge only the original bot-button callback, not a generic yes or text token.
    _ack_review_callback(callback_id)
    result=explicit_local_save(request,ctx,str(link['conversation_id']),data[len(CALLBACK_PREFIX):],
                               linked_chat=str(link['id']),observed_preview=message['text'])
    send(chat_id,result.reply)
    return result.status


def _ack_review_callback(callback_id: str) -> None:
    token=_bot_token()
    if not token:
        return
    payload=json.dumps({'callback_query_id':callback_id}).encode()
    request=urllib.request.Request(f'https://api.telegram.org/bot{token}/answerCallbackQuery',data=payload,
                                   headers={'Content-Type':'application/json'},method='POST')
    try:
        with urllib.request.urlopen(request,timeout=3) as response:  # noqa: S310  # nosec B310, fixed HTTPS host
            response.read(128)
    except Exception as exc:
        log_event('telegram.review_ack_failed',error_type=type(exc).__name__)


def _is_forwarded(msg: dict[str, Any]) -> bool:
    return any(msg.get(key) is not None for key in (
        "forward_origin", "forward_from", "forward_from_chat", "forward_sender_name", "forward_date",
    )) or msg.get("is_automatic_forward") is True


def _forwarded(msg: dict[str, Any], tenant_slug: str, chat_id: str, send: Sender) -> str:
    """A forwarded message is someone else's words: never run its text as a command or a yes/no answer."""
    with db_session() as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = ? AND status = 'active'", (tenant_slug,)).fetchone()
    if not tenant or not _is_linked(str(tenant["id"]), chat_id):
        return "ignored"
    send(chat_id, "That is a forwarded message, so I did not act on it. Tell me in your own words what to do with it. / هاي رسالة محوّلة، ما نفذت منها شي. قلي بكلامك شو بدك.")
    return "forwarded"


def _download_telegram_file(file_id: str) -> bytes | None:
    """Bot API getFile + file download. Returns None without a token or on failure; never logs the token."""
    import httpx

    token = _bot_token()
    if not token:
        return None
    try:
        info = httpx.post(f"https://api.telegram.org/bot{token}/getFile", json={"file_id": file_id}, timeout=15.0).json()
        path = (info.get("result") or {}).get("file_path")
        if not path:
            return None
        resp = httpx.get(f"https://api.telegram.org/file/bot{token}/{path}", timeout=60.0)
        return resp.content if resp.status_code == 200 else None
    except Exception:
        return None


def _default_transcribe(data: bytes, mime: str) -> str:
    """Production STT through the ported Voice class (env-configured keys)."""
    import asyncio
    import os

    from voice.voice import Voice

    data_dir = os.getenv("VOICE_DATA_DIR", "data/voice")
    api_key = os.getenv("GEMINI_API_KEY", "").strip()
    stt_model = os.getenv("STT_MODEL", "gemini-3.5-flash")
    return asyncio.run(Voice(data_dir, api_key, stt_model).transcribe(data, mime))


def _non_text(msg: dict[str, Any], tenant_slug: str, send: Sender, request: Request | None = None) -> str:
    """Voice notes are transcribed and answered like text (voice-in); other media gets one honest line."""
    chat_id = str(msg["chat"]["id"])
    if _dedupe(msg.get("update_id") if "update_id" in msg else None):
        return "ignored"
    with db_session() as conn:
        tenant = conn.execute("SELECT id FROM tenants WHERE slug = ? AND status = 'active'", (tenant_slug,)).fetchone()
    if not tenant:
        return "ignored"
    with db_session(tenant_id=str(tenant["id"])) as conn:
        link = conn.execute("SELECT id, user_id, conversation_id FROM telegram_links WHERE tenant_id = ? AND chat_id = ? AND revoked_at IS NULL", (str(tenant["id"]), chat_id)).fetchone()
    if not link:
        return "ignored"
    voice = msg.get("voice") or msg.get("audio")
    if text_only_pilot():
        send(chat_id, "هالنسخة التجريبية بتدعم النص بس. / This pilot supports text only.")
        return "text_only_pilot"
    if isinstance(voice, dict) and voice.get("file_id"):
        data = _download_telegram_file(str(voice["file_id"]))
        if not data:
            send(chat_id, "ما قدرت أنزّل التسجيل، جرّب تبعته من جديد. / Could not download the voice note, try again.")
            return "voice_download_failed"
        mime = str(voice.get("mime_type") or "audio/ogg")
        try:
            text = _default_transcribe(data, mime)
        except Exception:
            text = ""
        if not text or text.strip() in ("[غير مفهوم]", ""):
            send(chat_id, "ما فهمت التسجيل، احكيلي ياه نص أوعيده. / I could not understand the voice note; type it or resend.")
            return "voice_unclear"
        # Voice-in: answer the transcript like a typed message; short answers
        # also come back as voice (should_speak with user_sent_voice=True).
        return _chat(request, str(tenant["id"]), chat_id, dict(link), text.strip(), send, user_sent_voice=True)
    send(chat_id, "I only read text and voice messages for now. Write it or say it. / أقرأ النصوص والصوت حالياً، اكتبها أو احكيها.")
    return "non_text"


# Read-only slash commands that map to one catalog operation: no model call, no free-tier quota.
_READ_COMMANDS = {
    "/usage": "usage.get",
    "/approvals": "approvals.list",
    "/monitors": "monitors.list",
    "/notifications": "notifications.list",
    "/me": "me.get",
    "/contacts": "contacts.list",
}


def _is_linked(tenant_id: str, chat_id: str) -> bool:
    with db_session(tenant_id=tenant_id) as conn:
        return conn.execute("SELECT 1 FROM telegram_links WHERE tenant_id = ? AND chat_id = ? AND revoked_at IS NULL", (tenant_id, chat_id)).fetchone() is not None


def _redeem(tenant_id: str, chat_id: str, raw_code: str, send: Sender) -> str:
    ok, _retry = auth_rate_limiter.allow(f"tglink:{tenant_id}:{chat_id}", limit=5)
    if not ok:
        send(chat_id, BUSY_TEXT)
        return "rate_limited"
    code = "".join(raw_code.upper().split())
    if not code:
        send(chat_id, REFUSAL_TEXT)
        return "refused"
    code_hash = hash_token(code)
    with db_session(tenant_id=tenant_id) as conn:
        row = conn.execute("SELECT id, user_id, code_hash, expires_at, used_at FROM telegram_link_codes WHERE tenant_id = ? AND code_hash = ?", (tenant_id, code_hash)).fetchone()
        if not row or row["used_at"] is not None or is_past(row["expires_at"]) or not hmac.compare_digest(str(row["code_hash"]), code_hash):
            send(chat_id, LINK_BAD_TEXT)
            return "bad_code"
        now = utc_now()
        used = conn.execute("UPDATE telegram_link_codes SET used_at = ? WHERE id = ? AND used_at IS NULL", (now, str(row["id"])))
        if used.rowcount != 1:
            send(chat_id, LINK_BAD_TEXT)
            return "bad_code"
        user_id = str(row["user_id"])
        conn.execute("UPDATE telegram_links SET revoked_at = ? WHERE tenant_id = ? AND revoked_at IS NULL AND (user_id = ? OR chat_id = ?)", (now, tenant_id, user_id, chat_id))
        conn.execute("INSERT INTO telegram_links (id, tenant_id, user_id, chat_id, created_at) VALUES (?, ?, ?, ?, ?)", (str(uuid4()), tenant_id, user_id, chat_id, now))
        record_audit_event(conn, tenant_id=tenant_id, actor_type="user", actor_id=user_id, action="telegram.linked", resource_type="channel", resource_id="telegram", outcome="success")
    _reset_thread_context(chat_id)
    send(chat_id, LINK_OK_TEXT)
    return "linked"


def _create_linked_conversation(conn: Any, tenant_id: str, user_id: str, project_id: str | None = None) -> str | None:
    """Fresh conversation for a linked Telegram chat; None when the tenant has no project."""
    proj = conn.execute("""SELECT id FROM projects WHERE tenant_id = ? AND status = 'active'
        ORDER BY CASE WHEN id = ? THEN 0 WHEN owner_id = ? THEN 1 ELSE 2 END, created_at, id LIMIT 1""",
        (tenant_id,project_id,user_id)).fetchone()
    if not proj:
        return None
    conv_id = str(uuid4())
    now = utc_now()
    conn.execute(
        "INSERT INTO conversations (id, tenant_id, project_id, title, created_by, created_at, updated_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
        (conv_id, tenant_id, str(proj["id"]), "Telegram", user_id, now, now),
    )
    return conv_id


def _chat(request: Request | None, tenant_id: str, chat_id: str, link: dict[str, Any], text: str, send: Sender,
          user_sent_voice: bool = False, *, draft_direct: bool = False) -> str:
    from app import gmail_draft_chat, public_browser_fixture
    from app.conversations_api import _post_message, _shared_post_message
    from contracts import MessageCreateRequest

    private_pilot = rex_pilot_limits.private_chat_only()
    if private_pilot and text.startswith("/"):
        cmd = text.split()[0].split("@")[0].lower()
        if cmd != "/new":
            help_text = _t(is_arabic(text), "Rex is text chat only. Use /new to start a new conversation.",
                           "ريكس بهالنسخة للمحادثة النصّية بس. استخدم /new لتبلّش محادثة جديدة.")
            send(chat_id, help_text)
            return "pilot_help"

    user_id = str(link["user_id"])
    with db_session(tenant_id=tenant_id) as conn:
        m = conn.execute("SELECT role FROM tenant_memberships WHERE tenant_id = ? AND user_id = ? AND status = 'active'", (tenant_id, user_id)).fetchone()
        u = conn.execute("SELECT access_tier FROM users WHERE id = ?", (user_id,)).fetchone()
        if not m:
            send(chat_id, REFUSAL_TEXT)
            return "refused"
        # Read the current link again before routing. A revoked link, deleted
        # thread or corrupted pointer cannot become a reply destination.
        lock = ' FOR UPDATE' if conn.dialect=='postgresql' else ''
        current = conn.execute('''SELECT conversation_id FROM telegram_links
            WHERE id=? AND tenant_id=? AND user_id=? AND chat_id=? AND revoked_at IS NULL''' + lock,
            (str(link['id']),tenant_id,user_id,chat_id)).fetchone()
        if current is None:
            send(chat_id, REFUSAL_TEXT)
            return 'refused'
        pin=current['conversation_id']
        pinned = conn.execute('''SELECT c.id,c.project_id FROM conversations AS c JOIN projects AS p
            ON p.id=c.project_id AND p.tenant_id=c.tenant_id
            WHERE c.id=? AND c.tenant_id=? AND c.created_by=? AND c.deleted_at IS NULL AND p.status='active' ''',
            (pin,tenant_id,user_id)).fetchone() if pin else None
        cmd = text.split()[0].split("@")[0].lower() if text.split() else ""
        if cmd == "/new":
            conv_id = _create_linked_conversation(conn,tenant_id,user_id,str(pinned['project_id']) if pinned else None)
            if conv_id is None:
                send(chat_id, NO_PROJECT_TEXT)
                return "no_project"
            conn.execute("UPDATE telegram_links SET conversation_id = ? WHERE id = ?", (conv_id, str(link["id"])))
            _reset_thread_context(chat_id)
            send(chat_id, NEW_CONV_TEXT)
            return "new_conversation"
        conv_id = str(pinned['id']) if pinned else None
        if conv_id is None:
            if pin:
                _reset_thread_context(chat_id)
                send(chat_id,"That conversation is no longer available. Use /new to start a new one. / هالمحادثة ما عادت متاحة. استخدم /new لحتى تبلّش من جديد.")
                return 'thread_unavailable'
            recent = conn.execute('''SELECT c.id FROM conversations AS c JOIN projects AS p
                ON p.id=c.project_id AND p.tenant_id=c.tenant_id
                WHERE c.tenant_id=? AND c.created_by=? AND c.deleted_at IS NULL AND p.status='active'
                ORDER BY c.updated_at DESC,c.created_at DESC,c.id DESC LIMIT 1''',
                (tenant_id,user_id)).fetchone()
            conv_id=str(recent['id']) if recent else _create_linked_conversation(conn,tenant_id,user_id)
            if conv_id is None:
                send(chat_id, NO_PROJECT_TEXT)
                return "no_project"
            conn.execute("UPDATE telegram_links SET conversation_id = ? WHERE id = ?", (conv_id, str(link["id"])))
    ctx = TenantContext(tenant_id=tenant_id, user_id=user_id, role=Role(m["role"]), correlation_id=str(uuid4()), trace_id=str(uuid4()), access_tier=str((u and u["access_tier"]) or "chat_user"))
    if not text.startswith("/"):
        send_typing(chat_id)
    draft_intent = None if private_pilot else gmail_draft_chat.action_intent(request, ctx, text, direct_owner_text=draft_direct)
    browser_fixture = not private_pilot and public_browser_fixture.applies(request,ctx,text)
    shared_fixture = draft_intent is not None or browser_fixture
    if draft_intent is not None and len(text) > MAX_TEXT:
        send(chat_id, "الطلب أطول من حدّ المعاينة، ما جهّزت شي. / That is too long for a draft preview. Nothing prepared.")
        return "no_draft_preview"
    if not private_pilot and not shared_fixture:
        phone_reply = _try_phone(ctx, text, request, chat_id)
        if phone_reply is not None:
            send(chat_id, phone_reply)
            return "phone"
    if len(text) > MAX_TEXT:
        send(chat_id, f"Your message is longer than {MAX_TEXT} characters, so I only read the first part. / رسالتك أطول من {MAX_TEXT} حرف، قريت أولها بس.")
    body = MessageCreateRequest(content=text[:MAX_TEXT])
    if shared_fixture:
        resp = _shared_post_message(request, str(conv_id), body, ctx, draft_direct=draft_direct, draft_link=str(link["id"]))
    else:
        resp = _post_message(request, str(conv_id), body, ctx)  # type: ignore[arg-type]
    data: dict[str, Any] = {}
    try:
        data = json.loads(resp.body)["data"]
        reply = str(data.get("reply_content") or "")
    except Exception:  # noqa: BLE001
        reply = ""
    if not shared_fixture:
        reply = calm_reply(reply, text)
        if reply and not private_pilot:
            try:
                _maybe_send_voice(chat_id, text, reply, user_sent_voice=user_sent_voice)
            except Exception:
                pass  # voice is an enhancement; it must never break the text reply
    if reply:
        action = data.get("local_draft_preview",{}) if draft_intent is not None else {}
        fixture = gmail_draft_chat.configured_fixture(request,ctx) if action.get("action_enabled") else None
        if fixture and type(fixture.telegram_bot_id) is int:
            from app.gmail_draft_local_save import CALLBACK_PREFIX

            if len(reply.encode('utf-16-le')) > MAX_TEXT * 2:
                send(chat_id,"المعاينة طويلة لهالزر. اختصر النص وابعت الطلب من جديد. / Draft preview too long for one review button.")
            else:
                label="احفظ مسودة اختبار، بلا إرسال" if is_arabic(text.split('\n',1)[0]) else "Save test draft, don't send"
                send(chat_id,reply,review_button=(label,CALLBACK_PREFIX + action["id"]))  # type: ignore[call-arg]
        else:
            send(chat_id, reply)
    return "replied" if reply else "no_reply"


_RUDE = re.compile(r"(شاشة المهام|الحكي الفاضي|خلصنا من|tasks screen|stop talking|shut up)", re.I)
_EXEC_WORDS = re.compile(r"(افتح|ابعت|ارسل|أرسل|اتصل|شغل|طفي|ذكرني|open|send|call|turn (on|off)|remind|text )", re.I)


def calm_reply(reply: str, request_text: str) -> str:
    """Code-level tone guard on free chat replies: a knowledge or small-talk question never gets scolded or sent to the tasks screen.
    Only genuine execution requests may keep a pointer to the tasks screen."""
    if not reply or not _RUDE.search(reply) or _EXEC_WORDS.search(request_text or ""):
        return reply
    parts = [p for p in re.split(r"(?<=[.!؟?])\s+|\n+", reply) if p.strip() and not _RUDE.search(p)]
    if parts:
        return " ".join(parts).strip()
    ar = is_arabic(request_text or "")
    return _t(ar, "I don't have a solid answer to that one. Ask me another way and I will try again.", "ما عندي جواب مضبوط عن هاد السؤال. اسألني بطريقة تانية وبجرب مرة تانية.")


_REASONS = {
    "queue_full": "the phone queue is full, wait a minute",
    "unknown_kind": "I don't know that action",
    "invalid_payload": "the details were not valid",
    "not_supported_on_phone_yet": "the phone can't do that yet",
    "payload_too_large": "too much text",
}


HELP_EN = (
    "I can: control your phone (flashlight, ring, vibrate, open apps and links, read or tap the screen after your tap), "
    "manage tasks and to-dos, contacts, memory, monitors and approvals, check usage and status, do math and dates. "
    "Ask me anything: if it needs looking up, I search and answer with sources. "
    "Just write it in plain words. Commands: /help, /status, /tools, /tasks, /usage, /approvals, /monitors, /notifications, /contacts, /me, /time, /world, /pending, /cancel, /ping, /search, /weather, /fx, /prayer."
)
HELP_AR = (
    "بقدر: أتحكم بموبايلك (الفلاش، الرنين، الاهتزاز، فتح التطبيقات والروابط، قراءة الشاشة والضغط بعد موافقتك)، "
    "وأدير المهام والتذكيرات والجهات والذاكرة والمراقبات والموافقات، وأعطيك الاستهلاك والحالة، وأحسب وأحسب التواريخ. "
    "اسألني أي شي: إذا بدو بحث، بدور وبجاوبك مع المصادر. "
    "اكتب بكلامك العادي. الأوامر: /help و /status و /tools و /tasks و /usage و /approvals و /monitors و /notifications و /contacts و /me و /time و /world و /pending و /cancel و /ping و /search و /weather و /fx و /prayer."
)


def _status_text(ctx: TenantContext, ar: bool) -> str:
    """Answer /status straight from the database: no model call, so it costs no free-tier quota."""
    with db_session(tenant_id=ctx.tenant_id) as conn:
        dev = conn.execute(
            "SELECT last_seen_at FROM devices WHERE tenant_id = ? AND user_id = ? AND status = 'active' ORDER BY last_seen_at DESC LIMIT 1",
            (ctx.tenant_id, ctx.user_id),
        ).fetchone()
        rows = conn.execute("SELECT status, COUNT(*) AS n FROM tasks WHERE tenant_id = ? GROUP BY status", (ctx.tenant_id,)).fetchall()
    counts = {str(r["status"]): int(r["n"]) for r in rows}
    seen = str(dev["last_seen_at"])[:16].replace("T", " ") if dev and dev["last_seen_at"] else None
    phone = (f"phone last seen {seen} UTC" if seen else "phone: not paired") if not ar else (f"آخر ظهور للموبايل {seen} UTC" if seen else "الموبايل: مو مربوط")
    tasks = ", ".join(f"{k} {v}" for k, v in sorted(counts.items())) or ("no tasks" if not ar else "ما في مهام")
    return f"{phone}\n{'tasks' if not ar else 'المهام'}: {tasks}"


_WEB_SEARCH = re.compile(
    r"(شوف|دور|ابحث|بحث|فتش|search|look\s*up|google)\s.{0,25}(google|غوغل|جوجل|قوقل|النت|الانترنت|الإنترنت|internet|web|online)|(google|غوغل|جوجل)\s*(it|عن|لي)\b",
    re.I,
)


_WEB_SEARCH_STRIP = re.compile(r"(شوف|دور|ابحث|بحث|فتش|رو|ع|على|عن|في|search|look\\s*up|for|on|google|غوغل|جوجل|قوقل|النت|الانترنت|الإنترنت|internet|web|online|it)\\b", re.I)


def wants_web_search(text: str) -> bool:
    """True when the owner asks to search the internet, which chat cannot do (no device fallback either)."""
    return bool(_WEB_SEARCH.search(text or ""))


def _step_line(r: dict[str, Any]) -> str:
    """One plain line per phone step. Raw kinds, codes and error details never reach the owner."""
    st = str(r.get("status"))
    if st == "queued":
        return f"- {r.get('kind')}: sent to your phone"
    if st == "pending_approval":
        return f"- {r.get('kind')}: needs your tap in the app"
    if st == "rejected":
        why = _REASONS.get(str(r.get("reason") or ""))
        return "- I couldn't do that one" + (f": {why}" if why else "")
    return "- done"


_HISTORY: "OrderedDict[str, list[tuple[float, str, str]]]" = OrderedDict()
_PENDING: dict[str, tuple[float, list[dict[str, Any]]]] = {}
_YES = {"yes", "y", "ok", "confirm", "نعم", "اي", "ايه", "ايوا", "أيوا", "تمام", "موافق", "اكيد", "أكيد", "yep", "sure",
        "ايوه", "ايوة", "اه", "آه", "yeah", "yup", "اوكي", "أوكي", "اوك", "yes please", "do it", "نفذ", "نفّذ", "ok do it"}
_NO = {"no", "n", "cancel", "لا", "لأ", "الغي", "الغاء", "إلغاء", "ماتعمل", "stop", "no thanks", "لا تنفذ", "لا تعمل", "وقف", "خلص", "/cancel", "nope", "nah", "لاء", "مو لازم", "no don't"}
_TTL = 600.0
_PENDING_MAX = 50


def _remember_pending(chat_id: str, calls: list[dict[str, Any]]) -> None:
    """Store a call waiting for the owner's yes. Expired entries and anything past the cap are dropped so the dict cannot grow."""
    import time

    now = time.time()
    for k in [k for k, v in _PENDING.items() if now - v[0] >= _TTL]:
        _PENDING.pop(k, None)
    while len(_PENDING) >= _PENDING_MAX:
        _PENDING.pop(min(_PENDING, key=lambda k: _PENDING[k][0]), None)
    _PENDING[chat_id] = (now, calls)


MAX_HISTORY_CHARS = 1500


def _reset_thread_context(chat_id: str) -> None:
    """A new or re-linked thread must never reuse a phone-plan confirmation."""
    _PENDING.pop(chat_id,None)
    _HISTORY.pop(chat_id,None)


def _hist(chat_id: str) -> str:
    import time

    now = time.time()
    rows = [r for r in _HISTORY.get(chat_id, []) if now - r[0] < 900][-6:]
    lines = [f"{who}: {txt[:300]}" for _t, who, txt in rows]
    # Keep the newest lines that fit, so the planner prompt stays small on the free tier.
    kept: list[str] = []
    total = 0
    for line in reversed(lines):
        if total + len(line) > MAX_HISTORY_CHARS:
            break
        kept.append(line)
        total += len(line) + 1
    return "\n".join(reversed(kept))


def _remember(chat_id: str, who: str, txt: str) -> None:
    import time

    _HISTORY.setdefault(chat_id, []).append((time.time(), who, txt))
    _HISTORY[chat_id] = _HISTORY[chat_id][-12:]
    while len(_HISTORY) > 20:
        _HISTORY.popitem(last=False)


def _model_probe_text(ar: bool, *, live: bool = False) -> str:
    """Known model status by default; live probe only when explicitly requested."""
    from app.conversations_api import _get_chat_router

    router = _get_chat_router()
    if live:
        results = router.probe()
        if not results:
            return _t(ar, "No models are configured.", "ما في نماذج مضبوطة حاليا.")
        lines = []
        for r in results:
            if r["ok"]:
                lines.append(f"✅ {r['provider']}:{r['model_id']}")
            else:
                lines.append(f"❌ {r['provider']}:{r['model_id']} - {r['reason_ar' if ar else 'reason_en']}")
        header = _t(ar, "Live model probe (one small call per model):", "فحص النماذج المباشر (اتصال صغير لكل نموذج):")
        return header + "\n" + "\n".join(lines)
    status = router.status()
    if not status:
        return _t(ar, "No models are configured.", "ما في نماذج مضبوطة حاليا.")
    lines = []
    for r in status:
        if not r["configured"]:
            lines.append(f"⚪ {r['provider']}:{r['model_id']} - " + _t(ar, "not configured", "مو مضبوط"))
        elif r["cooldown_skip"]:
            lines.append(f"⏸️ {r['provider']}:{r['model_id']} - {r['last_failure_ar' if ar else 'last_failure_en']}")
        else:
            reason = r["last_failure_ar" if ar else "last_failure_en"]
            lines.append(f"✅ {r['provider']}:{r['model_id']}" + (f" - {_t(ar, 'last issue', 'آخر مشكلة')}: {reason}" if reason else ""))
    header = _t(ar, "Model status (no live calls; /model probe for a live check):", "حالة النماذج (بدون اتصالات؛ /model probe للفحص المباشر):")
    return header + "\n" + "\n".join(lines)


def _try_phone(ctx: TenantContext, text: str, request: Request | None = None, chat_id: str = "") -> str | None:
    """Owner-only: route free text through the planner. Returns the reply, or None to use normal chat."""
    if rex_pilot_limits.private_chat_only():
        return None
    import time

    from app import chat_actions, phone_nl
    from app import answer_quality
    from app.lockdown import allowed_emails

    with db_session(tenant_id=ctx.tenant_id) as conn:
        u = conn.execute("SELECT email, access_tier FROM users WHERE id = ?", (ctx.user_id,)).fetchone()
        owner = bool(u) and (str(u["access_tier"]) == "super_admin" or str(u["email"]).strip().lower() in allowed_emails())
        dev = conn.execute(
            "SELECT id FROM devices WHERE tenant_id = ? AND user_id = ? AND status = 'active' ORDER BY last_seen_at DESC, created_at DESC LIMIT 1",
            (ctx.tenant_id, ctx.user_id),
        ).fetchone() if owner else None
    if not owner:
        return None
    # A waiting confirmation is answered by a plain yes or no, nothing else is read as consent.
    ar = is_arabic(text)
    cmd = text.split()[0].split("@")[0].lower() if text.split() else ""
    if cmd == "/help":
        return HELP_AR if ar else HELP_EN
    if cmd == "/tools":
        from app import brain

        return brain.capabilities_text(chat_actions.TOOLS, chat_actions.API_OPS)
    if cmd == "/status":
        return _status_text(ctx, ar)
    # Slash commands that need no model call: free-tier quota is kept for real requests.
    if cmd == "/ping":
        return "pong"
    if cmd == "/model":
        # Default: known status only (configuration + recorded failures), zero
        # network. A live probe runs one call per model and can churn free-tier
        # quota, so it only runs on the explicit "/model probe" subcommand.
        live = text.split(None, 1)[1].strip().lower() == "probe" if len(text.split(None, 1)) > 1 else False
        return _model_probe_text(ar, live=live)
    if cmd in _READ_COMMANDS:
        return chat_actions.run_call(request, ctx, {"tool": "api", "args": {"op": _READ_COMMANDS[cmd]}})
    if cmd == "/world":
        return chat_actions.run_call(request, ctx, {"tool": "time.world", "args": {}})
    if cmd == "/time":
        return chat_actions.run_call(request, ctx, {"tool": "time.now", "args": {}})
    if cmd == "/tasks":
        return chat_actions.run_call(request, ctx, {"tool": "task.list", "args": {"limit": 8}})
    if cmd in ("/pending", "/cancel", "/stop"):
        waiting = _PENDING.get(chat_id)
        live = bool(waiting) and time.time() - waiting[0] < _TTL
        if cmd == "/pending":
            return (_t(ar, "Waiting for your yes: ", "ناطر موافقتك: ") + chat_actions.describe(waiting[1]) + _t(ar, f" ({max(1, int((_TTL - (time.time() - waiting[0])) // 60) + 1)} min left)", f" (باقي {max(1, int((_TTL - (time.time() - waiting[0])) // 60) + 1)} دقيقة)")) if live else _t(ar, "Nothing is waiting for your yes.", "ما في شي ناطر موافقتك.")
        _PENDING.pop(chat_id, None)
        return _t(ar, "Dropped. Nothing will run.", "تمام، انلغى. ما رح ينفذ شي.") if live else _t(ar, "Nothing is waiting for your yes.", "ما في شي ناطر موافقتك.")
    if cmd in ("/search", "/weather", "/fx", "/prayer", "/news"):
        return localize_reply(live_command(cmd, text.split(None, 1)[1] if len(text.split(None, 1)) > 1 else "") or "", ar)
    if re.fullmatch(r"/[a-z_]{1,32}", cmd) and cmd not in ("/start", "/link"):
        return _t(ar, "I don't know that command. Send /help.", "ما بعرف هاد الأمر. ابعت /help.")
    pend = _PENDING.get(chat_id)
    word = text.strip().lower().strip(".!؟? ")
    if pend and time.time() - pend[0] < _TTL and word in (_YES | _NO):
        _PENDING.pop(chat_id, None)
        if word in _NO:
            return _t(ar, "Okay, not doing it.", "تمام، ما رح أعملها.")
        return humanize_tool_errors(chat_actions.run_calls(request, ctx, pend[1], "telegram"), ar)
    if pend and time.time() - pend[0] >= _TTL and word in _YES:
        _PENDING.pop(chat_id, None)
        return _t(ar, "That confirmation expired after 10 minutes, so I did nothing. Ask me again.", "انتهت صلاحية التأكيد بعد ١٠ دقايق، فما نفذت شي. اطلبها مرة تانية.")
    if not wants_web_search(text):
        from app import quick_answers, verified_source_reply

        # batch 24 item 22: the quick path gets the same repeat guard as the action path.
        from app import suggestions as _sug

        last_bot = next((txt for _t, who, txt in reversed(_HISTORY.get(chat_id, [])) if who == "bot"), "")
        quick = quick_answers.answer(text, last_offer=_sug.last_offer_of(last_bot), enable_provider_lookups=verified_source_reply.lookups_enabled(), provider_allowlist=verified_source_reply.provider_allowlist())
        if quick:
            log_event("chat.answer_path", layer="quick", surface="telegram")
            _remember(chat_id, "owner", text)
            from app.verified_source_reply import PLACEHOLDER, ProviderReply

            external = isinstance(quick, ProviderReply)
            quick = localize_reply(quick, is_arabic(text))
            _remember(chat_id, "bot", PLACEHOLDER if external else quick[:600])
            return quick
    # batch 23 items 1-7+13-17: the shared answer_quality sets (fresh facts, officeholders,
    # gold, nearby places, current events) take the same search path as local superlatives.
    if (wants_lookup(text) or answer_quality.wants_lookup(text) or answer_quality.wants_web_search(text)) and not wants_web_search(text):
        from app import live_tools

        try:
            found = live_tools.web_search({"query": live_tools.clean_query(text)[:200]})
        except ValueError as exc:
            found = str(exc)
        if found.startswith("I searched but found no reliable results"):
            log_event("chat.answer_path", layer="search_empty", surface="telegram")
            _remember(chat_id, "owner", text)
            empty = answer_quality.failure_line("search_empty", ar)
            _remember(chat_id, "bot", empty)
            return empty
        ans = answer_quality.synthesize_answer(text, found, ar)
        if ans:
            found = answer_quality.guard_reply(ans, question=text, grounding_text=found, ar=ar, plain=True)
            log_event("chat.answer_path", layer="synthesis", surface="telegram")
        else:
            found = localize_reply(found, is_arabic(text))
            log_event("chat.answer_path", layer="live", surface="telegram")
        _remember(chat_id, "owner", text)
        _remember(chat_id, "bot", found[:600])
        return found
    if wants_web_search(text):
        from app import live_tools

        q = re.sub(_WEB_SEARCH_STRIP, " ", text).strip(" .؟?!") or text
        try:
            found = live_tools.web_search({"query": q[:200]})
        except ValueError:
            log_event("chat.answer_path", layer="search_failed", surface="telegram")
            return answer_quality.failure_line("search_failed", ar)
        if found.startswith("I searched but found no reliable results"):
            log_event("chat.answer_path", layer="search_empty", surface="telegram")
            return answer_quality.failure_line("search_empty", ar)
        ans = answer_quality.synthesize_answer(text, found, ar)
        if ans:
            log_event("chat.answer_path", layer="synthesis", surface="telegram")
            return answer_quality.guard_reply(ans, question=text, grounding_text=found, ar=ar, plain=True)
        log_event("chat.answer_path", layer="live", surface="telegram")
        return localize_reply(found, ar)
    dropped = chat_actions.describe(pend[1]) if pend else ""
    _PENDING.pop(chat_id, None)
    try:
        phone_nl.check_limits(ctx.user_id)
        mode, say, results = phone_nl.run_plan(ctx, str(dev["id"]) if dev else None, text[: phone_nl.MAX_TEXT], source="telegram", history=_hist(chat_id))
    except ApiError as exc:
        if exc.status_code == 429:
            return answer_quality.failure_line("rate_limited", ar)
        log_event("telegram.phone_failed", error_type=type(exc).__name__)
        if exc.status_code in (502, 503):
            # honest line instead of silence when the model itself cannot answer
            return answer_quality.failure_line("provider", ar)
        return None
    except Exception as exc:  # noqa: BLE001 - fall back to normal chat
        from providers.llm import LLMQuotaExhausted

        log_event("telegram.phone_failed", error_type=type(exc).__name__)
        if isinstance(exc, LLMQuotaExhausted):
            return answer_quality.failure_line("quota", ar)
        return None
    if mode == "chat":
        say = calm_reply(say or "", text).strip()
        log_event("chat.answer_path", layer="model", surface="telegram")
        if say:
            _remember(chat_id, "owner", text)
            _remember(chat_id, "bot", say)
        return say or None
    _remember(chat_id, "owner", text)
    if mode == "ask":
        reply = say or _t(ar, "Can you say that again with more detail?", "فيك تعيدها بتفصيل أكتر؟")
    elif mode == "action":
        calls = [c for c in results if chat_actions.valid(c)]
        if not calls:
            from app import brain

            why = brain.explain_invalid(results, chat_actions.TOOLS, chat_actions.API_OPS)
            reply = say or _t(ar, "I can't do that one yet.", "هاي ما بقدر أعملها لسا.")
            if why:
                reply += f"\n({why})"
        elif chat_actions.needs_confirm(calls):
            _remember_pending(chat_id, calls)
            reply = _t(
                ar,
                f"{say}\nI will do: {chat_actions.describe(calls)}\nReply yes to confirm or no to drop it.",
                f"{say}\nرح أنفذ: {chat_actions.describe(calls)}\nجاوب نعم للتأكيد أو لا للإلغاء.",
            )
        else:
            reply = humanize_tool_errors(chat_actions.run_calls(request, ctx, fill_missing_query(calls, text), "telegram"), ar)
            if len(calls) == 1:
                from app import suggestions

                last_bot = next((txt for _t, who, txt in reversed(_HISTORY.get(chat_id, [])) if who == "bot"), "")
                sug = suggestions.for_answer(str(calls[0].get("tool")), reply or "", ar, last_offer=suggestions.last_offer_of(last_bot))
                if sug:
                    reply = (reply or "") + "\n" + sug
                    log_event("suggestion.shown", tool=str(calls[0].get("tool")), surface="telegram")
    elif mode == "nodevice":
        reply = _t(ar, "Your phone is not linked to A30 yet, so I can't control it.", "موبايلك مو مربوط مع A30 لسا، فما بقدر أتحكم فيه.")
    else:
        lines = [say] if say else []
        lines += [_step_line(r) for r in results]
        reply = "\n".join(lines) or _t(ar, "Nothing to do.", "ما في شي لأعمله.")
    if dropped:
        note = _t(ar, f"(The earlier action waiting for your yes was dropped: {dropped[:120]})", f"(الأمر السابق اللي كان ناطر موافقتك انلغى: {dropped[:120]})")
        reply = f"{note}\n{reply}"
    _remember(chat_id, "bot", reply)
    return reply
