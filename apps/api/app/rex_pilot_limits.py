"""Capability limits for the isolated Rex chat host, not global app policy.

These are intent gates, not proof that a backend action happened. Unavailable
requests get an honest fixed reply before fixture dispatch, model calls or
side effects. General writing and questions still pass through to chat.
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass

from jobs.reminders import is_reminder_request

_ARABIC = re.compile(r"[\u0621-\u064A]")
_TIDY = str.maketrans({"أ":"ا", "إ":"ا", "آ":"ا", "ى":"ي", "ـ":None})
_POLITE = r"(?:(?:لو سمحت|ممكن|بدي|فيك|رجاء)\s+)?"
_REMINDER_AS_TEXT_AR = re.compile(
    _POLITE + r"(?:ترجم(?:لي)?\b|(?:شو|ما)\s+معن(?:ي|ى)\b|اذا\s+قلت\b|"
    r"اكتب(?:لي)?\s+(?:قص(?:ة|ه)|مثال|جمل(?:ة|ه|تين)|حوار|نص)\s+(?:عن|فيها|فيه|بتتضمن|بيتضمن|يتضمن|تتضمن)\b)"
)
_REMINDER_AS_TEXT_EN = re.compile(r"(?:(?:please|could you|can you)\s+)?(?:translate\b|what does\b|if i say\b|write\s+(?:a|an)\s+(?:story|dialogue|example|sentence)\s+(?:about|with|using|that (?:says|includes))\b)")
_RENAME_AR = re.compile(_POLITE + r"(?:غير|عدل|بدل|سمي)(?:لي|لنا)?\s+(?:(?:اسم|عنوان)\s+)?(?:ال)?قائم(?:ه|ة|ت[يكنها]+)(?:\b|\s)")
_RENAME_EN = re.compile(r"(?:(?:please|could you|can you)\s+)?(?:rename|change the name of)\s+(?:my\s+|the\s+|this\s+)?(?:\S+\s+){0,5}lists?\b")
_READ_AR = re.compile(_POLITE + r"(?:شوف(?:لي)?|شيك(?:لي)?|تاكد(?:لي)?|خبرني|قل(?:لي)?|اعرف|بتعرف)\s+[^.!؟]{0,58}(?:قرا|شاف|اطلع علي|قراءة)\s*[^.!؟]{0,42}(?:رسال(?:ة|ه|تي|تك|ته)|المسج|الميسج)")
_READ_EN = re.compile(r"(?:(?:please|could you|can you)\s+)?(?:check|see|tell me|find out)\s+[^.!?]{0,80}(?:read|seen|opened)\s+[^.!?]{0,50}\b(?:message|text|dm)\b")

_BRIEF_AR = re.compile(_POLITE + r"(?:الغ[ي]?|احذف|شيل|وقف|جدول|ابعث|ابعت|ارسل|عطيني|اعطيني|هات|جهز|بعتلي)?\s*(?:لي\s+|ال)?(?:ملخص|بريفينغ)\s*(?:الصباح|صباحي|يومي|اليوم|كل\s*يوم|اليومي)\b")
_BRIEF_EN = re.compile(r"(?:(?:please|can you|could you)\s+)?(?:(?:schedule|cancel|send|set up|show|give|start|stop)\s+)?(?:me\s+)?(?:a\s+|my\s+|the\s+)?(?:daily|morning)\s+brief\b")
_SEARCH_AR = re.compile(_POLITE + r"(?:افتح(?:ي|لي)?|ابحث(?:ي|لي)?|دور(?:لي)?|فتش(?:لي)?|شيك(?:لي)?|اقرا(?:لي)?)\s+(?:(?:ع|على|عن|بال)\s*)?(?:الويب|غوغل|جوجل|ويب|النت|نت|انترنت|الانترنت|رابط\b|https?://)")
_SEARCH_EN = re.compile(r"(?:(?:please|can you|could you)\s+)?(?:search|browse|google|open|read|visit|check)\s+(?:the web\b|online\b|on the web\b|https?://)")


@dataclass(frozen=True)
class LimitNotice:
    kind: str
    text: str


def private_chat_only() -> bool:
    return os.getenv("A30_REX_PRIVATE_CHAT_ONLY", "") == "1"


def reply_for_unavailable_action(text: str) -> LimitNotice | None:
    if not private_chat_only():
        return None
    cleaned = "".join(ch for ch in unicodedata.normalize("NFKC", text) if unicodedata.category(ch) not in {"Mn", "Cf"})
    normalized = " ".join(cleaned.translate(_TIDY).casefold().split())
    if not normalized:
        return None
    ar = bool(_ARABIC.search(normalized))
    # This isolated pilot has no independently verified reminder delivery path.
    # Stay closed even if someone starts a worker without expanding pilot scope.
    reminder_as_text = _REMINDER_AS_TEXT_AR.match(normalized) or _REMINDER_AS_TEXT_EN.match(normalized)
    if not reminder_as_text and is_reminder_request(cleaned):
        return LimitNotice("reminder", "التذكيرات مو مفعّلة بهالنسخة. ما حفظت تذكير، وما رح يوصلك تنبيه." if ar else "Reminders aren't enabled in this pilot. I didn't save a reminder or schedule an alert.")
    if _BRIEF_AR.match(normalized) or _BRIEF_EN.match(normalized):
        return LimitNotice("daily_brief", "الملخّص اليومي مو متاح بهالنسخة. ما غيّرت أي اشتراك أو موعد." if ar else "Daily briefs aren't available in this pilot. I didn't change any subscription or schedule.")
    if _SEARCH_AR.match(normalized) or _SEARCH_EN.match(normalized):
        return LimitNotice("web_research", "ما فيني افتح صفحات أو أبحث عالويب بهالنسخة. إذا بتلصق النص هون، فيني ساعدك فيه." if ar else "I can't open pages or search the web in this pilot. If you paste the text here, I can help with it.")
    if _RENAME_AR.match(normalized) or _RENAME_EN.match(normalized):
        return LimitNotice("list_rename", "تغيير أسماء القوائم مو متاح بهالنسخة. ما تغيّر اسم أي قائمة." if ar else "List renaming isn't available in this pilot. No list name changed.")
    if _READ_AR.match(normalized) or _READ_EN.match(normalized):
        return LimitNotice("message_read_state", "ما عندي إيصال قراءة لهالرسالة، فما بقدر أكّد إذا انقرت. ما أرسلت أي متابعة." if ar else "I don't have a read receipt for that message, so I can't tell whether it was read. I didn't send a follow-up.")
    return None
