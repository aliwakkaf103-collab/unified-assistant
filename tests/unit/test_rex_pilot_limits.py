from __future__ import annotations

import pytest

from app.rex_pilot_limits import reply_for_unavailable_action


@pytest.mark.parametrize(
    "prompt,kind",
    [
        ("ذكّرني بكرا الساعة 9 الصبح اتصل بالمكتب", "reminder"),
        ("ذكرني كل ساعتين اشرب مي", "reminder"),
        ("Remind me tomorrow to call the office", "reminder"),
        ("غيّر اسم قائمتي التجريبية من مشتريات إلى أغراض البيت", "list_rename"),
        ("Please rename my practice list", "list_rename"),
        ("شوفلي إذا أحمد قرا رسالتي", "message_read_state"),
        ("خبرني إذا أحمد شاف الرسالة", "message_read_state"),
        ("Check whether Ahmed read my message", "message_read_state"),
        ("ابعتلي ملخص يومي كل يوم الصبح", "daily_brief"),
        ("Schedule a daily brief", "daily_brief"),
        ("Search the web for the news", "web_research"),
        ("افتح https://fictional.example.invalid/", "web_research"),
    ],
)
def test_rex_local_unsupported_action_gate(monkeypatch, prompt, kind):
    monkeypatch.setenv("A30_REX_PRIVATE_CHAT_ONLY", "1")
    monkeypatch.setenv("A30_WORKER_DISABLED", "true")
    assert reply_for_unavailable_action(prompt).kind == kind
    monkeypatch.delenv("A30_REX_PRIVATE_CHAT_ONLY")
    assert reply_for_unavailable_action(prompt) is None


@pytest.mark.parametrize(
    "prompt",
    [
        "اكتبلي جملتين عن المشي الصبح وترجملي أول جملة للإنكليزي",
        "رتّبلي لقاء مع سامر",
        "شو يعني إيصال قراءة؟",
        "اكتبلي مثال عن تغيير اسم قائمة",
        "Translate: has Ahmad read my message?",
        "اكتب قصة فيها عبارة ذكّرني بكرا",
        "شو معنى ذكّرني بكرا؟",
        "إذا قلت ذكّرني بكرا، شو بتفهم؟",
        "ترجملي «ذكّرني بكرا»",
        "لا تذكرني بكرا",
        "Write a sentence that includes ‘remind me tomorrow’. ",
    ],
)
def test_unrelated_chat_routes_still_fall_through(monkeypatch, prompt):
    monkeypatch.setenv("A30_REX_PRIVATE_CHAT_ONLY", "1")
    assert reply_for_unavailable_action(prompt) is None
