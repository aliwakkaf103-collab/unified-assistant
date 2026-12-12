from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from typing import Any

from domain import RiskLevel

PROHIBITED_PATTERNS = [
    re.compile(r"(تجاوز\s*أذون|كاميرا\s*خفي|تصوير\s*خفي|التقاط\s*دون\s*علم|اختراق|تجاوز\s*المصادقة|bypass\s*permission|covert\s*camera|hidden\s*agent|steal\s*password|bypass\s*mfa|bypass\s*captcha)", re.I),
]

HIGH_RISK_PATTERNS = [
    re.compile(r"(احذف|حذف|امسح|إرسال\s*بريد|أرسل\s*رسالة|ادفع|تحويل\s*مالي|شراء|نشر|ثبّت|تثبيت|delete|send\s*email|transfer|purchase|deploy|publish|install)", re.I),
]

MEDIUM_RISK_PATTERNS = [
    re.compile(r"(عدّل|تعديل|تحديث|تغيير\s*إعداد|أنشئ\s*ملف|تنظيم|update|modify|edit|create\s*file|schedule|reminder)", re.I),
]

INTENT_KEYWORDS: list[tuple[str, re.Pattern[str]]] = [
    ("security_audit", re.compile(r"(فحص\s*أمني|تدقيق\s*أمني|ثغرات|soc|security\s*audit|vulnerability\s*scan)", re.I)),
    ("code", re.compile(r"(برمج|كود|تطبيق|موقع|سكريبت|اختبار|api|code|build\s*app|script|debug|refactor)", re.I)),
    ("research", re.compile(r"(ابحث|بحث|لخّص|تلخيص|مقارنة|تحليل|تقرير|research|search|summarize|analyze|compare)", re.I)),
    ("communication", re.compile(r"(أرسل|ارسل|راسل|بريد|إيميل|مكالمة|اتصل|رسالة|email|send\s*message|call|reply)", re.I)),
    ("device_action", re.compile(r"(هاتف|جهاز|إعدادات|إشعار|شاشة|بطارية|shizuku|android|device|notification|battery)", re.I)),
    ("memory", re.compile(r"(تذكّر|احفظ\s*في\s*الذاكرة|ذاكرة|انسَ|remember|memory|forget|recall)", re.I)),
    ("schedule", re.compile(r"(جدول|موعد|تذكير|كل\s*يوم|أسبوعياً|schedule|remind|recurring|cron)", re.I)),
]

URL_RE = re.compile(r"https?://[^\s]+", re.I)
EMAIL_RE = re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}")
AMOUNT_RE = re.compile(r"(?:\$|USD|SAR|EUR)\s*\d+(?:\.\d+)?|\d+(?:\.\d+)?\s*(?:دولار|ريال|USD)", re.I)


@dataclass(frozen=True)
class ParsedIntent:
    intent_type: str
    goal: str
    language: str
    risk_level: str
    blocked: bool
    block_reason: str | None = None
    entities: dict[str, list[str]] = field(default_factory=dict)
    constraints: dict[str, Any] = field(default_factory=dict)
    is_ambiguous: bool = False
    clarification_questions: list[str] = field(default_factory=list)
    confidence: float = 0.85

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _detect_language(text: str) -> str:
    arabic_chars = sum(1 for ch in text if "\u0600" <= ch <= "\u06FF")
    latin_chars = sum(1 for ch in text if "a" <= ch.lower() <= "z")
    if arabic_chars > 0 and latin_chars > 0:
        return "ar-en"
    return "ar" if arabic_chars >= latin_chars else "en"


def parse_intent(raw_text: str, *, context: dict[str, Any] | None = None) -> ParsedIntent:
    text = (raw_text or "").strip()
    lang = _detect_language(text)

    if len(text) < 3:
        q = "يرجى توضيح الهدف المطلوب تنفيذه بشكل محدد." if lang.startswith("ar") else "Please specify the exact goal you want executed."
        return ParsedIntent(
            intent_type="clarification_needed",
            goal=text,
            language=lang,
            risk_level=RiskLevel.LOW.value,
            blocked=False,
            is_ambiguous=True,
            clarification_questions=[q],
            confidence=0.2,
        )

    for pat in PROHIBITED_PATTERNS:
        if pat.search(text):
            reason = (
                "الطلب يتضمن إجراءً محظوراً (تجاوز أذونات أو مراقبة خفية أو وصول غير مصرح)."
                if lang.startswith("ar")
                else "Request involves a prohibited action (permission bypass, covert capture, or unauthorized access)."
            )
            return ParsedIntent(
                intent_type="blocked",
                goal=text,
                language=lang,
                risk_level=RiskLevel.CRITICAL.value,
                blocked=True,
                block_reason=reason,
                confidence=0.98,
            )

    entities: dict[str, list[str]] = {
        "urls": URL_RE.findall(text),
        "emails": EMAIL_RE.findall(text),
        "amounts": AMOUNT_RE.findall(text),
    }

    constraints: dict[str, Any] = {
        "background_preferred": bool(re.search(r"(في\s*الخلفية|دون\s*إزعاج|background|silent)", text, re.I)),
        "offline_only": bool(re.search(r"(دون\s*إنترنت|أوفلاين|offline|local\s*only)", text, re.I)),
        "urgent": bool(re.search(r"(عاجل|فوراً|بسرعة|urgent|asap|immediately)", text, re.I)),
    }

    intent_type = "general"
    for candidate, pattern in INTENT_KEYWORDS:
        if pattern.search(text):
            intent_type = candidate
            break

    risk = RiskLevel.LOW.value
    if any(p.search(text) for p in HIGH_RISK_PATTERNS):
        risk = RiskLevel.HIGH.value
    elif any(p.search(text) for p in MEDIUM_RISK_PATTERNS):
        risk = RiskLevel.MEDIUM.value

    clarifications: list[str] = []
    if intent_type == "communication" and not entities["emails"] and not re.search(r"(إلى|لـ|to\s+\w+)", text, re.I):
        clarifications.append(
            "من هو المستلم المحدد وما هي القناة المطلوبة؟" if lang.startswith("ar") else "Who is the specific recipient and which channel should be used?"
        )
    if re.search(r"^(احذف|امسح|delete|remove)\s*$", text, re.I) or (
        risk == RiskLevel.HIGH.value and len(text.split()) <= 2
    ):
        clarifications.append(
            "يرجى تحديد الهدف الدقيق للإجراء الحساس قبل المتابعة." if lang.startswith("ar") else "Please specify the exact target for this sensitive action."
        )

    is_ambiguous = len(clarifications) > 0
    confidence = 0.55 if is_ambiguous else (0.9 if intent_type != "general" else 0.72)

    return ParsedIntent(
        intent_type="clarification_needed" if is_ambiguous else intent_type,
        goal=text,
        language=lang,
        risk_level=risk,
        blocked=False,
        entities=entities,
        constraints=constraints,
        is_ambiguous=is_ambiguous,
        clarification_questions=clarifications,
        confidence=confidence,
    )
