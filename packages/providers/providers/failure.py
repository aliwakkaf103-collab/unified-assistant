"""Provider failure classification, cooldown policy and honest reasons.

Ported from Korona v4.84 (app/brain/router.py classify_error + reason tables)
and generalized for the unified router. Free-tier models are volatile: quota
is temporary, while retired/auth/bad-endpoint/empty answers mean the model
should be skipped until the next probe window.
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

CLASSES = ("quota", "retired", "auth", "timeout", "empty", "bad_endpoint", "other")

# A recent failure of one of these classes skips the model in normal traffic;
# quota and timeouts are temporary and never skip.
HARD_DEAD = {"retired", "auth", "bad_endpoint", "empty"}

REASON_AR = {
    "quota": "الحصة المجانية خلصت مؤقتا (429)",
    "retired": "النموذج انسحب أو تغيّر اسمه (404)",
    "auth": "المفتاح ما انقبل أو ما عنده صلاحية (401/403)",
    "timeout": "ما ردّ بالوقت المحدد",
    "empty": "ردّ برد فاضي بلا نص",
    "bad_endpoint": "العنوان رجّع رد مو بصيغة الذكاء الاصطناعي (مثلا كلمة OK فقط): مشكلة عند المزوّد أو بالتوكن أو بالعنوان",
    "other": "خطأ غير معروف من المزوّد",
}

REASON_EN = {
    "quota": "free quota temporarily exhausted (429)",
    "retired": "model retired or renamed (404)",
    "auth": "key rejected or lacks permission (401/403)",
    "timeout": "no answer within the timeout",
    "empty": "answered with an empty reply",
    "bad_endpoint": "endpoint returned a non-chat response (e.g. plain OK): provider, token or address problem",
    "other": "unknown provider error",
}

COOLDOWN_SECONDS = 30 * 60


def classify_error(exc: BaseException) -> str:
    """-> 'quota' | 'retired' | 'auth' | 'timeout' | 'bad_endpoint' | 'other'."""
    name = type(exc).__name__.lower()
    code = getattr(exc, "status_code", None)
    text = str(exc)[:400].lower()
    if code == 429 or "ratelimit" in name or any(
        k in text for k in ("429", "quota", "rate limit", "rate_limit", "resource_exhausted", "resource exhausted", "too many requests")
    ):
        return "quota"
    if code == 404 or "notfound" in name or any(
        k in text for k in ("404", "not found", "decommission", "deprecated", "no longer", "does not exist", "retired", "unknown model")
    ):
        return "retired"
    if code in (401, 403) or "authentication" in name or "permission" in name or any(
        k in text for k in ("401", "403", "invalid api key", "unauthorized", "forbidden", "api key")
    ):
        return "auth"
    if "timeout" in name or "timed out" in text:
        return "timeout"
    if any(k in text for k in ("expecting value", "jsondecode", "'str' object", "invalid response", "unable to parse", "could not parse", "no attribute 'choices'")) or (
        "internalserver" in name and len(text.strip()) < 80 and "ok" in text
    ):
        return "bad_endpoint"  # answered with something that is not a chat completion
    return "other"


@dataclass
class FailureRecord:
    cls: str
    at: float
    detail: str = ""


@dataclass
class FailureMemory:
    """Latest failure class per provider:model, with the probe-window cooldown."""

    cooldown_seconds: float = COOLDOWN_SECONDS
    records: dict[str, FailureRecord] = field(default_factory=dict)

    def record(self, key: str, exc: BaseException) -> str:
        cls = classify_error(exc)
        self.records[key] = FailureRecord(cls=cls, at=time.monotonic(), detail=type(exc).__name__)
        return cls

    def skipped(self, key: str, *, now: float | None = None) -> bool:
        """True when the latest failure is a hard-dead class inside the cooldown window."""
        rec = self.records.get(key)
        if rec is None or rec.cls not in HARD_DEAD:
            return False
        current = time.monotonic() if now is None else now
        return (current - rec.at) < self.cooldown_seconds

    def report(self, *, ar: bool = True) -> dict[str, str]:
        """Honest per-model reason strings for the latest recorded failures."""
        reasons = REASON_AR if ar else REASON_EN
        return {key: reasons.get(rec.cls, rec.cls) for key, rec in self.records.items()}
