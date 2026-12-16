"""Offline chat acceptance, modeled as two synthetic providers and one ticket store."""
from dataclasses import replace
from pathlib import Path
import sys

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "apps/api"))
from app.gmail_draft_journey import (  # noqa: E402
    Binding, Intent, Outcome, Preview, Readiness, Receipt, Route, choose_route,
    matches_review, preview, recognize, result_text, validated_draft,
)


@pytest.mark.parametrize(("text", "intent"), [
    ("بدي تجهّزلي مسودة على الجيميل", Intent.GMAIL_DRAFT),
    ("ممكن تكتبيلي مسوّدة عالـ Gmail وما تبعتيها", Intent.GMAIL_DRAFT),
    ("جهّز مسودة بجيميل من دون ما تنبعت", Intent.GMAIL_DRAFT),
    ("اكتب مسودة Gmail وبعتلي ياها", Intent.UNSUPPORTED),
    ("Save a Gmail draft, then send it", Intent.UNSUPPORTED),
    ("Draft a Gmail message without sending", Intent.GMAIL_DRAFT),
    ("Write a draft for me to review here", Intent.CHAT_DRAFT),
    ("How do I make a Gmail draft?", Intent.OTHER),
    ("She said: save a Gmail draft", Intent.OTHER),
    ('Create a Gmail draft\nSubject: send today\nBody: send help', Intent.GMAIL_DRAFT),
    ('Create a Gmail draft "send help"', Intent.GMAIL_DRAFT),
    ("yes", Intent.OTHER),
])
def test_intent(text, intent):
    assert recognize(text, direct_owner_text=True) is intent


def test_forward_is_not_an_instruction():
    assert recognize("Save a Gmail draft", direct_owner_text=False) is Intent.UNTRUSTED


@pytest.mark.parametrize(("status", "allowed", "browser", "started", "expected"), [
    (Readiness.READY, True, Readiness.READY, False, Route.CONNECTOR),
    (Readiness.ABSENT, True, Readiness.READY, False, Route.BROWSER),
    (Readiness.ABSENT, False, Readiness.READY, False, None),
    (Readiness.ABSENT, True, Readiness.BLOCKED, False, None),
    (Readiness.BLOCKED, True, Readiness.READY, False, None),
    (Readiness.ABSENT, True, Readiness.READY, True, None),
    (Readiness.READY, True, Readiness.READY, True, None),
])
def test_route_lock(status, allowed, browser, started, expected):
    assert choose_route(status, browser, browser_permitted=allowed, attempt_started=started) is expected


def draft_preview(route):
    return Preview("review-1", Binding("t1", "owner", "thread", "linked-channel-1", "test-mailbox-1"),
                   validated_draft("to@example.invalid", "موعد", "مرحبا، شو رأيك بكرا؟"),
                   route, "test@example.invalid", 1000, True)


@pytest.mark.parametrize("route", list(Route))
def test_local_preview_and_exact_unsent_receipt(route):
    p = draft_preview(route)
    receipt = Receipt(p.id, p.digest, p.binding, p.route, p.synthetic, Outcome.VERIFIED, "fixture-draft-1")
    plan = preview(p, ar=True)
    assert "ما حفظت شي لسا" in plan and "بلا إرسال" in plan and "مرحبا، شو رأيك بكرا؟" in plan
    accepted = dict(reviewed_id=p.id, reviewed_digest=p.digest, now=999, direct_explicit_confirmation=True)
    assert matches_review(p, p.binding, **accepted)
    for key in vars(p.binding):
        assert not matches_review(p, replace(p.binding, **{key: "other"}), **accepted)
    assert not matches_review(p, p.binding, **(accepted | {"now": 1000}))
    assert not matches_review(p, p.binding, **(accepted | {"direct_explicit_confirmation": False}))
    assert not matches_review(replace(p, route=list(set(Route)-{route})[0]), p.binding, **accepted)
    assert not matches_review(replace(p, draft=replace(p.draft, body="edited")), p.binding, **accepted)
    assert "Nothing was saved to a Gmail account" in result_text(p, receipt, ar=False)
    assert "unverified" in result_text(p, replace(receipt, synthetic=False), ar=False)
    assert "unverified" in result_text(p, replace(receipt, draft_id=""), ar=False)
    assert "unverified" in result_text(p, replace(receipt, outcome=Outcome.UNKNOWN), ar=False)


@pytest.mark.parametrize(("recipient", "subject", "body"), [
    ("", "Review", "text"), ("a@a.invalid, b@b.invalid", "Review", "text"),
    ("a@a.invalid", "Review\nBcc: b@b.invalid", "text"),
    ("a@a.invalid", "Review", ""), ("a@a.invalid", "Review", "line\x00"),
])
def test_missing_or_unsafe_fields(recipient, subject, body):
    with pytest.raises(ValueError):
        validated_draft(recipient, subject, body)
