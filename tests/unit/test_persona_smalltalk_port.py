"""Unified slice 3b: Korona smalltalk/capability layer ported into packages/persona.

Cases ported from Korona v4.84 tests/test_smalltalk.py (the dependency-free
seven; the bot-webhook case stays with the channel layer port).
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
PERSONA_PKG = str(ROOT_DIR / "packages" / "persona")
if PERSONA_PKG not in sys.path:
    sys.path.insert(0, PERSONA_PKG)

import pytest  # noqa: E402

from persona.smalltalk import CAPABILITY_ANSWER, SmalltalkSkill  # noqa: E402


@pytest.mark.parametrize("t", ["شو فيك تساعدني", "شو بتعرف تعمل", "قلي قدراتك", "شو ممكن تساعدني فيه", "what can you do", "شو قدراتك"])
async def test_capability_questions_get_the_direct_answer(t):
    out = await SmalltalkSkill().try_handle(1, t)
    assert out == CAPABILITY_ANSWER and "الملخّص اليومي" in out and "بولّد" not in out and "أنا مساعدك" in out


@pytest.mark.parametrize("t", ["شو اخبارك", "شو أخبارك", "شو اخبارك اليوم", "شو اخبارك هالأيام", "كيفك", "شلونك", "مرحبا", "هلا والله كيفك"])
async def test_smalltalk_gets_a_fixed_reply(t):
    out = await SmalltalkSkill().try_handle(1, t)
    assert out and "مصادر" not in out and "الطابق" not in out and "إنترنت" not in out


async def test_greeting_replies_rotate_per_chat():
    sk = SmalltalkSkill()
    a, b = await sk.try_handle(7, "كيفك"), await sk.try_handle(7, "كيفك")
    assert a != b and a == await sk.try_handle(8, "كيفك")


async def test_special_replies():
    sk = SmalltalkSkill()
    assert "صباح" in await sk.try_handle(1, "صباح الخير") and "مساء" in await sk.try_handle(1, "مساء الخير")
    assert await sk.try_handle(1, "شكرا الك") == "العفو، أي وقت." and await sk.try_handle(1, "مع السلامة") == "مع السلامة، بتمنالك يوم حلو."


@pytest.mark.parametrize("t", ["شو أخبار المباراة", "شو اخبار سوريا اليوم", "كيفك بس بدي اسألك عن التقويم", "شو فيك تساعدني بموضوع المشروع بكرة",
                               "كيف بقدر ساعدك", "بدي صورة", "شو سعر الذهب اليوم", "عطيني صوره الشمس"])
async def test_real_questions_pass_through(t):
    assert await SmalltalkSkill().try_handle(1, t) is None


async def test_arabizi_smalltalk_hits_the_same_fixed_answers():
    sk = SmalltalkSkill()
    assert await sk.try_handle(1, "shu fiik tsa3edni") == CAPABILITY_ANSWER
    assert await sk.try_handle(1, "kifak") is not None
