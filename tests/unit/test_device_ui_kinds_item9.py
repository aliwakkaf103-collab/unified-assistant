"""Item 9 server slice: accessibility ui_* command kinds are allowlisted, validated and always need approval."""
from __future__ import annotations

import sys
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parents[2]
for _pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    _p = str(ROOT_DIR / _pkg)
    if _p not in sys.path:
        sys.path.insert(0, _p)

from app.device_command_policy import COMMAND_ALLOWLIST, command_requires_approval, validate_command_payload

UI_KINDS = ("device.ui_read", "device.ui_tap", "device.ui_type", "device.ui_key", "device.ui_scroll")


@pytest.mark.parametrize("kind", UI_KINDS)
def test_ui_kinds_are_listed_and_need_approval(kind):
    assert kind in COMMAND_ALLOWLIST
    assert command_requires_approval(kind)


def test_plain_safe_kinds_still_skip_approval():
    assert not command_requires_approval("device.torch")
    assert not command_requires_approval("device.open_app")


@pytest.mark.parametrize(
    "kind,payload",
    [
        ("device.ui_read", {}),
        ("device.ui_tap", {"text": "Send"}),
        ("device.ui_type", {"text": "hello", "package": "com.whatsapp"}),
        ("device.ui_key", {"key": "back"}),
        ("device.ui_scroll", {"direction": "down"}),
    ],
)
def test_valid_ui_payloads(kind, payload):
    assert validate_command_payload(kind, payload) is None


@pytest.mark.parametrize(
    "kind,payload",
    [
        ("device.ui_read", {"x": 1}),
        ("device.ui_tap", {}),
        ("device.ui_tap", {"text": "  "}),
        ("device.ui_tap", {"text": "a" * 101}),
        ("device.ui_tap", {"x": 10, "y": 20}),
        ("device.ui_type", {"text": "hi"}),
        ("device.ui_type", {"text": "hi", "package": "not a package"}),
        ("device.ui_type", {"text": "a" * 501, "package": "com.whatsapp"}),
        ("device.ui_key", {"key": "power"}),
        ("device.ui_scroll", {"direction": "left"}),
    ],
)
def test_invalid_ui_payloads(kind, payload):
    assert validate_command_payload(kind, payload) is not None
