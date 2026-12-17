"""Inert fixtures only. Pilot voice traffic must never reach a provider or chat dispatch."""
from contextlib import contextmanager
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app import chat_api, telegram_channel as tg
from app.config import text_only_pilot
from app.deps import ApiError


def _fail(*_args, **_kwargs):
    pytest.fail('text-only pilot crossed a voice processing boundary')


@pytest.mark.parametrize('field,forwarded', [('voice', False), ('voice', True), ('audio', False), ('audio', True)])
def test_inbound_telegram_audio_does_not_download_transcribe_or_dispatch(monkeypatch, field, forwarded):
    monkeypatch.setenv('A30_TEXT_ONLY_PILOT', 'true')
    monkeypatch.setattr(tg, '_seen_updates', {})
    for name in ('_download_telegram_file', '_default_transcribe', '_chat', 'send_telegram_voice'):
        monkeypatch.setattr(tg, name, _fail)

    @contextmanager
    def db_session(*, tenant_id=None):
        response = {'id': 'tenant'} if tenant_id is None else {'id': 'link', 'user_id': 'fixture', 'conversation_id': None}
        yield SimpleNamespace(execute=lambda *_: SimpleNamespace(fetchone=lambda: response))

    monkeypatch.setattr(tg, 'db_session', db_session)
    msg = {'chat': {'id': 7, 'type': 'private'}, field: {'file_id': 'inert-fixture'}}
    if forwarded:
        msg['forward_origin'] = {'type': 'hidden_user', 'sender_user_name': 'Synthetic fixture', 'date': 1}
    send = Mock()
    update = {'update_id': 1, 'message': msg}
    # Forwarded media takes the untrusted-content refusal before the normal media path.
    expected = 'forwarded' if forwarded else 'text_only_pilot'
    assert tg.process_update(update, 'pilot', None, send) == expected
    assert tg.process_update(update, 'pilot', None, send) == 'ignored'
    send.assert_called_once()
    assert send.call_args.args[0] == '7'
    notice = 'That is a forwarded message, so I did not act on it.' if forwarded else 'This pilot supports text only.'
    assert notice in send.call_args.args[1]


def test_telegram_speech_output_remains_off_even_when_requested(monkeypatch):
    monkeypatch.setenv('A30_TEXT_ONLY_PILOT', 'true')
    monkeypatch.setattr(tg, 'send_telegram_voice', _fail)
    assert tg._maybe_send_voice('7', 'Read aloud', 'Synthetic fixture', user_sent_voice=True, synthesize=_fail) is False


@pytest.mark.parametrize('handler', [chat_api._transcribe_voice, chat_api._speak_reply])
def test_web_handlers_fail_before_processing_voice(monkeypatch, handler):
    monkeypatch.setenv('A30_TEXT_ONLY_PILOT', 'true')
    monkeypatch.setattr(chat_api, '_voice_slot', _fail)
    monkeypatch.setattr(chat_api, 'db_session', _fail)
    with pytest.raises(ApiError) as exc:
        handler(None, SimpleNamespace(), None)
    assert 'disabled' in str(exc.value).lower()


def test_existing_non_pilot_behavior_is_not_changed_by_unset_flag(monkeypatch):
    monkeypatch.delenv('A30_TEXT_ONLY_PILOT', raising=False)
    assert not text_only_pilot()
