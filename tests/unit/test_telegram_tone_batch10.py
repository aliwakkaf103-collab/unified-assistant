from app import brain, telegram_channel as tc


def test_web_search_detected():
    for t in ["شوف ع غوغل سعر الدولار", "رو دور ع غوغل", "search google for pizza", "look up this on the internet", "google it"]:
        assert tc.wants_web_search(t), t
    for t in ["remind me to call mom", "ذكرني اتصل بأمي", "what is a google doc"]:
        assert not tc.wants_web_search(t), t


def test_step_line_is_clean():
    r = tc._step_line({"kind": "device.open_app", "status": "rejected", "reason": "invalid_payload"})
    assert "device." not in r and "not allowed" not in r and "open_app" not in r
    assert tc._step_line({"kind": "x", "status": "queued"}) == "- x: sent to your phone"
    assert "weird" not in tc._step_line({"kind": "x", "status": "weird"})


def test_guide_forbids_scolding():
    assert "Never scold" in brain.GUIDE and len(brain.GUIDE) < 16000
