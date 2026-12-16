import io
import wave

import pytest

from app import intent_router, phone_bridge_preview as phone
from providers import search, voice_preview as voice
from providers.tool_gateway import ProductionToolGateway


def test_ddg_keyless_but_off_by_default(monkeypatch):
    monkeypatch.delenv('A30_SEARCH_PROVIDER', raising=False)
    assert not search.search_enabled()
    monkeypatch.setenv('A30_SEARCH_PROVIDER', 'ddg')
    monkeypatch.delenv('A30_SEARCH_API_KEY', raising=False)
    calls = []

    def data(url, *args):
        calls.append(url)
        return {'Heading': 'Damascus', 'Abstract': '<b>Topic</b> summary', 'AbstractURL': 'https://example.com/topic',
                'RelatedTopics': [{'Text': 'No', 'FirstURL': 'https://not-allowed@example.com/'}]}

    rows = search.get_provider(data).search('damascus', 3)
    assert search.search_enabled() and len(rows) == 1
    assert rows[0].snippet == 'Topic summary' and rows[0].as_dict()['untrusted_content'] is True
    assert 'api.duckduckgo.com/' in calls[0]
    assert search.DuckDuckGoInstantAnswers(lambda *_: {'RelatedTopics': 1}).search('x', 8) == []


def test_intent_is_a_hint_not_a_command():
    for phrase in ('send a message', 'ابعت رسالة'):
        assert intent_router.classify(phrase) == 'action_candidate'
    for phrase in ('search for public documents', 'ابحث عن وثائق عامة'):
        assert intent_router.classify(phrase) == 'search'
    for phrase in ("don't send it", 'لا تبعت شي', 'what does delete do?', 'افتح التطبيق؟'):
        assert intent_router.classify(phrase) == 'chat'


def test_voice_preview_is_offline_and_contains_no_content():
    buf = io.BytesIO()
    with wave.open(buf, 'wb') as wav:
        wav.setparams((1, 2, 16000, 16, 'NONE', 'not compressed'))
        wav.writeframes(bytes(32))
    stt = voice.transcribe_preview(buf.getvalue())
    assert stt['external_call_made'] is False and stt['duration_ms'] == 1
    assert 'audio' not in stt and stt['requires_user_authorization_for_egress']
    tts = voice.synthesize_preview('أهلا وسهلا')
    assert 'أهلا وسهلا' not in str(tts) and not tts['external_call_made']
    with pytest.raises(ValueError):
        voice.transcribe_preview(buf.getvalue()[:-2])
    assert not any(t['name'].startswith('voice.') for t in ProductionToolGateway().list_tools())


def test_phone_draft_binds_scope_and_refuses_mutation():
    ctx = dict(tenant='tenant-01', device='device-01', packages=frozenset({'org.example.notes'}), key=b'K'*32)
    draft = phone.prepare(**ctx, now=100, action='open_app', argument='org.example.notes')
    assert len(phone.verify_preview(draft, **ctx, now=101)) == 64
    for scope, stamp in ((dict(ctx, device='device-02'), 101), (ctx, 220), (ctx, 99)):
        with pytest.raises(ValueError):
            phone.verify_preview(draft, **scope, now=stamp)
    draft['draft']['argument'] = 'org.example.other'
    with pytest.raises(ValueError):
        phone.verify_preview(draft, **ctx, now=101)
    with pytest.raises(ValueError):
        phone.prepare(**ctx, now=100, action='send_message', argument='sample')
