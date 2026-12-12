"""Synthetic Bot API replies only. No real bot or credentials."""
import io
import json
import urllib.error

import pytest

from app import telegram_channel as tg


@pytest.mark.parametrize(("response", "expected"), [
    (b'{"ok":true,"result":{"message_id":123}}', tg.TelegramDelivery.DELIVERED),
    (b'{"ok":true,"result":{}}', tg.TelegramDelivery.UNCERTAIN),
    (b'not-json', tg.TelegramDelivery.UNCERTAIN),
    (TimeoutError(), tg.TelegramDelivery.UNCERTAIN),
])
def test_transport_acknowledgement(monkeypatch, response, expected):
    calls = []

    def urlopen(*args, **kwargs):
        calls.append(True)
        if isinstance(response, Exception):
            raise response
        return io.BytesIO(response)

    monkeypatch.setattr(tg.urllib.request, "urlopen", urlopen)
    assert tg._send_part("dummy", "1", "hello") is expected
    assert len(calls) == 1


def test_long_rate_limit_does_not_retry_early(monkeypatch):
    calls = []

    def limited(*args, **kwargs):
        calls.append(True)
        raise urllib.error.HTTPError("unused", 429, "rate limited", {}, io.BytesIO(json.dumps({"parameters": {"retry_after": 60}}).encode()))

    monkeypatch.setattr(tg.urllib.request, "urlopen", limited)
    assert tg._send_part("dummy", "1", "hello", sleep=lambda _: pytest.fail("must not sleep")) is tg.TelegramDelivery.REJECTED
    assert len(calls) == 1


def test_partial_message_is_uncertain_and_no_further_part_is_sent(monkeypatch):
    monkeypatch.setenv("TELEGRAM_BOT_TOKEN", "dummy")
    monkeypatch.setattr(tg, "split_message", lambda _: ["one", "two", "three"])
    sent = []

    def send(_, __, part):
        sent.append(part)
        return tg.TelegramDelivery.DELIVERED if part == "one" else tg.TelegramDelivery.REJECTED

    monkeypatch.setattr(tg, "_send_part", send)
    assert tg.send_telegram_message("1", "hello") is tg.TelegramDelivery.UNCERTAIN
    assert sent == ["one", "two"]


@pytest.mark.parametrize("state", list(tg.TelegramDelivery))
def test_scheduled_message_preserves_unacknowledged_content_in_app(monkeypatch, state):
    from unittest.mock import Mock

    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"chat_id": "123"}
    transmit = Mock(return_value=state)
    monkeypatch.setattr(tg, "send_telegram_message", transmit)
    tg.deliver_scheduled_message(conn, "T", "U", "brief", "Title", "Full content")
    transmit.assert_called_once_with("123", "Full content")
    if state is tg.TelegramDelivery.DELIVERED:
        assert conn.execute.call_count == 1
        conn.commit.assert_not_called()
    else:
        assert conn.execute.call_count == 2
        assert conn.execute.call_args.args[1][1:6] == ("T", "U", "brief", "Title", "Full content")
        conn.commit.assert_called_once()


def test_ambiguous_send_with_failed_fallback_is_not_a_safe_retry(monkeypatch):
    from unittest.mock import Mock

    from jobs.delivery import DeliveryUncertain

    conn = Mock()
    conn.execute.return_value.fetchone.return_value = {"chat_id": "123"}
    conn.commit.side_effect = RuntimeError("synthetic write failure")
    monkeypatch.setattr(tg, "send_telegram_message", lambda *_: tg.TelegramDelivery.UNCERTAIN)
    with pytest.raises(DeliveryUncertain):
        tg.deliver_scheduled_message(conn, "T", "U", "reminder", "Title", "Full content")
