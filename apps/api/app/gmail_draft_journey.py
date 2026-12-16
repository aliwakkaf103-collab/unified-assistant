"""Chat-side contract for a Gmail draft pilot; no provider calls or production wiring.

A transport is selected before review. Its receipt can only change an exact
reviewed proposal into a verified result, never authorize another attempt.
"""
from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import asdict, dataclass
from enum import Enum


class Route(str, Enum):
    CONNECTOR = "connector"
    BROWSER = "browser"


class Readiness(str, Enum):
    READY = "ready"
    ABSENT = "absent"  # Capability absent for this action, before any attempt.
    BLOCKED = "blocked"  # Permission/account/challenge/outage, not absence.


class Intent(str, Enum):
    OTHER = "other"
    CHAT_DRAFT = "chat_draft"
    GMAIL_DRAFT = "gmail_draft"
    UNSUPPORTED = "unsupported"
    UNTRUSTED = "untrusted"


_GMAIL = re.compile(r"(?<!\w)(?:gmail|g-mail|(?:ع|ب)?(?:ال)?(?:جيميل|جي\s*ميل|جيمال))(?!\w)", re.I)
_DRAFT = re.compile(r"\b(?:draft|unsent)\b|مسود|مسوّد|بدون إ?رسال|بلا (?:ما )?(?:ت?نبعت|ت?بعتها)", re.I)
_REQUEST = re.compile(r"^(?:please\s+)?(?:draft|write|make|save|create|prepare|put|leave|can you|i want|بدي|فيني|ممكن|لو سمحت|اعم[لي]+|أعم[لي]+|اكتب|أكتب|خل[يّ]|حضر|حضّر|جهز|جهّز|احفظ|أحفظ|حط)(?:\b|(?<=ي))", re.I)
_SEND = re.compile(r"\b(?:send|deliver|submit|schedule)\b|(?:(?:و)?(?:ابعت|ابعتي|بعتي|أرسل|ارسل|ارسلي|انشر|جدول)|وبعت(?:ها|ي)?|ورجيها)", re.I)
_NO_SEND = re.compile(r"\b(?:without (?:sending|send)|(?:do not|don't|dont|never|not to)\s+send|unsent)\b|(?:من دون|بدون|بلا|ما|لا)\s+(?:ما\s+)?(?:ت?بعت(?:ها|ي)?|ت?نبعت|ت?رسل(?:ها|ي)?|إ?رسال)", re.I)
_SAVE = re.compile(r"\b(?:save|create|put|leave)\b|احفظ|أحفظ|حط|خلّي|خلي", re.I)
_ADDRESS = re.compile(r"[A-Za-z0-9][A-Za-z0-9._%+\-]*@[A-Za-z0-9](?:[A-Za-z0-9.\-]*[A-Za-z0-9])?\.[A-Za-z]{2,63}")


def recognize(text: str, *, direct_owner_text: bool) -> Intent:
    """Conservative pilot hint. Never read a subject/body or quote as an instruction."""
    command = unicodedata.normalize("NFC", text).strip().split("\n", 1)[0]
    command = re.split(r"\s[\"“«]|ال(?:عنوان|موضوع|نص)\s*:|\b(?:Subject|Body)\s*:", command, maxsplit=1, flags=re.I)[0]
    if not _REQUEST.search(command) or not (_GMAIL.search(command) or _DRAFT.search(command)):
        return Intent.OTHER
    if not direct_owner_text:
        return Intent.UNTRUSTED
    if _SEND.search(_NO_SEND.sub("", command)):
        return Intent.UNSUPPORTED
    if _GMAIL.search(command) and (_DRAFT.search(command) or _SAVE.search(command)):
        return Intent.GMAIL_DRAFT
    return Intent.CHAT_DRAFT if _DRAFT.search(command) else Intent.OTHER


def choose_route(connector: Readiness, browser: Readiness, *, browser_permitted: bool, attempt_started: bool = False) -> Route | None:
    if attempt_started:
        return None
    if connector is Readiness.READY:
        return Route.CONNECTOR
    if connector is Readiness.ABSENT and browser is Readiness.READY and browser_permitted:
        return Route.BROWSER
    return None


@dataclass(frozen=True)
class Binding:
    tenant_id: str
    actor_id: str
    conversation_id: str
    context_id: str  # Same authenticated web session or linked private chat.
    account_id: str  # Stable verified provider identity, not browser slot/index.


@dataclass(frozen=True)
class Draft:
    recipient: str
    subject: str
    body: str


def validated_draft(recipient: str, subject: str, body: str) -> Draft:
    if not is_mailbox(recipient):
        raise ValueError("exactly one recipient address is required")
    if not subject.strip() or len(subject) > 240 or any(unicodedata.category(c).startswith("C") for c in subject):
        raise ValueError("a single-line subject is required")
    if not body.strip() or len(body) > 3000 or any(unicodedata.category(c).startswith("C") and c not in "\n\t" for c in body):
        raise ValueError("a plain-text draft body is required")
    return Draft(recipient, subject, body)


def is_mailbox(address: str) -> bool:
    return len(address) <= 254 and _ADDRESS.fullmatch(address) is not None


@dataclass(frozen=True)
class Preview:
    id: str
    binding: Binding
    draft: Draft
    route: Route
    account_address: str
    expires_at: int
    synthetic: bool

    @property
    def digest(self) -> str:
        exact = {"operation": "gmail.draft.create", **asdict(self)}
        return hashlib.sha256(json.dumps(exact, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def preview(proposal: Preview, *, ar: bool) -> str:
    route = ("من المتصفح السحابي" if proposal.route is Route.BROWSER else "من ربط Gmail") if ar else ("via the cloud browser" if proposal.route is Route.BROWSER else "via the Gmail connector")
    d = proposal.draft
    if ar:
        fixture = "تجربة محلية، ما رح تغيّر شي بحساب Gmail.\n" if proposal.synthetic else ""
        return f"{fixture}ما حفظت شي لسا. رح تنحفظ كمسودة بلا إرسال {route}.\nالحساب: {proposal.account_address}\nإلى: {d.recipient}\nالموضوع: {d.subject}\n\n{d.body}"
    fixture = "Local rehearsal. This won't change a Gmail account.\n" if proposal.synthetic else ""
    return f"{fixture}Nothing saved yet. Draft only, no send, {route}.\nAccount: {proposal.account_address}\nTo: {d.recipient}\nSubject: {d.subject}\n\n{d.body}"


def matches_review(proposal: Preview, binding: Binding, *, reviewed_id: str, reviewed_digest: str, now: int, direct_explicit_confirmation: bool) -> bool:
    """Validation only. Caller must read the stored proposal and atomically claim it once."""
    return (direct_explicit_confirmation and proposal.binding == binding and bool(proposal.id)
            and all(asdict(binding).values()) and proposal.id == reviewed_id and proposal.digest == reviewed_digest
            and now < proposal.expires_at and is_mailbox(proposal.account_address)
            and _valid_payload(proposal.draft))


def _valid_payload(draft: Draft) -> bool:
    try:
        validated_draft(draft.recipient, draft.subject, draft.body)
    except ValueError:
        return False
    return True


class Outcome(str, Enum):
    VERIFIED = "verified"
    NOT_STARTED = "not_started"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class Receipt:
    proposal_id: str
    proposal_digest: str
    binding: Binding
    route: Route
    synthetic: bool
    outcome: Outcome
    draft_id: str = ""


def result_text(proposal: Preview, receipt: Receipt, *, ar: bool) -> str:
    exact = (receipt.proposal_id == proposal.id and receipt.proposal_digest == proposal.digest
             and receipt.binding == proposal.binding and receipt.route is proposal.route and receipt.synthetic == proposal.synthetic)
    if exact and receipt.outcome is Outcome.VERIFIED and receipt.draft_id.strip():
        if proposal.synthetic:
            return "نجحت التجربة المحلية. ما انحفظ شي بحساب Gmail وما انبعت شي." if ar else "Local rehearsal passed. Nothing was saved to a Gmail account or sent."
        return "المسودة موجودة بقسم المسودات بـ Gmail. ما انبعت شي." if ar else "The draft is in Gmail Drafts. Nothing was sent."
    if exact and receipt.outcome is Outcome.NOT_STARTED:
        return "ما بلّشت الحفظ، وما انبعت شي." if ar else "I didn't start saving the draft. Nothing was sent."
    return "ما تأكدت إذا انحفظت المسودة. لازم نتحقق من المسودات قبل أي محاولة تانية." if ar else "The draft save is unverified. Check Drafts before trying again."
