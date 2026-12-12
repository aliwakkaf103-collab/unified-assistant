"""Sync dispatch for deterministic helper answers on the shared reply path.

The chat reply path is synchronous; the helper skills are async (httpx). Each
call runs the skill in a fresh loop. The skill factory is injectable so tests
and the acceptance scenario can bind MockTransport clients without network.
"""
from __future__ import annotations

import asyncio
import logging
from collections.abc import Callable

log = logging.getLogger("helpers.dispatch")


def _default_factory():
    from helpers.prayer import Prayer, PrayerSkill
    from helpers.rates import Rates, RatesSkill
    from helpers.weather import Weather, WeatherSkill
    from helpers.wiki import Wiki, WikiSkill

    return [WeatherSkill(Weather()), PrayerSkill(Prayer()), RatesSkill(Rates()), WikiSkill(Wiki())]


_skill_factory: Callable[[], list] = _default_factory


def set_skill_factory(factory: Callable[[], list]) -> None:
    global _skill_factory
    _skill_factory = factory


def answer(chat_id: int, text: str) -> str | None:
    """First deterministic helper answer for a message, or None to fall through.

    Helper failures are logged and fall through to the normal reply path; a
    helper never breaks chat.
    """
    for skill in _skill_factory():
        try:
            out = asyncio.run(skill.try_handle(chat_id, text))
        except Exception:
            log.warning("helper %s failed", type(skill).__name__, exc_info=True)
            continue
        if out:
            return out
    return None
