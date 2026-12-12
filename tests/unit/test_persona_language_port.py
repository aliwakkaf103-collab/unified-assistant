"""Unified slice 3: Korona persona/language layer ported into packages/persona.

These cases are ported from Korona v4.84 (tests/test_langdetect.py,
tests/test_dialect.py, and the dependency-free parts of tests/test_arabizi.py)
and run against the ported modules, proving the language routing survives the
move unchanged.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
PERSONA_PKG = str(ROOT_DIR / "packages" / "persona")
if PERSONA_PKG not in sys.path:
    sys.path.insert(0, PERSONA_PKG)

import pytest  # noqa: E402

from persona.arabizi import candidates, looks_arabizi  # noqa: E402
from persona.dialect import EXAMPLES, GLOSSARY, prompt_block  # noqa: E402
from persona.langdetect import detect, hint_for  # noqa: E402
from persona.prompts import GENERIC_PERSONA, PERSONA  # noqa: E402


@pytest.mark.parametrize("t,exp", [
    ("what is the weather in Damascus today", "en"), ("can you summarize this article for me", "en"), ("hello", "en"),
    ("play the mp3 file please", "en"), ("I have 3 apples and 7 pears", "en"),
    ("shou fi jdid ya habibi", "arabizi"), ("kifak ana ktir mnih", "arabizi"), ("3ml le 7aki ma3 ahmad yalla", "arabizi"),
    ("mar7aba kifak", "arabizi"),
    ("شو في جديد", "ar_levant"), ("بدي ذكرني بكرا", "ar_levant"), ("هلق وين وصلنا", "ar_levant"), ("كتير منيح هيك", "ar_levant"),
    ("ماذا حدث اليوم في الأخبار", "ar_msa"), ("هل يمكنك مساعدتي في كتابة رسالة", "ar_msa"), ("أريد أن أعرف لماذا تأخر الطلب", "ar_msa"),
    ("مرحبا", "ar"), ("12345", "other"), ("😀", "other"), ("", "other"),
    ("شو رأيك بـ Python وFastAPI", "ar_levant"),
])
def test_detect(t, exp):
    assert detect(t) == exp


def test_hints_only_when_the_reply_style_should_change():
    assert "بالإنجليزي" in hint_for("please translate this to French")
    assert "Arabizi" in hint_for("shou fi jdid")


def test_glossary_and_examples_are_sane():
    assert len(GLOSSARY) >= 40 and GLOSSARY["هلق"] == "الآن" and GLOSSARY["رح"] == "سوف"
    assert len(EXAMPLES) >= 3


def test_block_is_in_both_personas_and_bounded():
    b = prompt_block()
    assert b in PERSONA and b in GENERIC_PERSONA
    assert len(b) < 2200  # keeps the prompt cheap on free-tier models


def test_looks_arabizi_signals():
    assert looks_arabizi("3tini soura l shams") and looks_arabizi("shu a5barak") and looks_arabizi("barmajli apk la3be")
    assert not looks_arabizi("show me a picture of a cat") and not looks_arabizi("عطيني صورة") and not looks_arabizi("")
    assert not looks_arabizi("2026") and not looks_arabizi("play mp3 now please")


def test_detect_digit_strength():
    assert detect("3tini soura l shams") == "arabizi" and detect("la3be 7ilwe") == "arabizi"
    assert detect("play mp3 now") == "en" and detect("h264 file") == "en"


def test_candidates_transliterate_and_attach_the_article():
    c = candidates("3tini soura l shams")
    assert "عطيني صوره الشمس" in c and len(c) <= 96
    assert "عطيني صوره فيل من النت" in candidates("3tini soura feel men l net")
    assert candidates("show me a picture of a cat") == []


def test_candidates_keep_tech_terms_latin():
    c = candidates("barmajli apk la3be")
    assert any("برمجلي apk" in x for x in c)


def test_staged_order_surfaces_single_token_deviations_early():
    c = candidates("3tini soura l shams")
    assert c.index("عطيني صوره الشمس") < 40


def test_doubled_letters_and_final_ya_readings():
    assert "شو بتعرف عني" in candidates("shu bt3ref 3anne")  # doubled n is emphasis
    assert any(v.startswith("انس") for v in candidates("insa l ahwe"))  # initial i reads as alef, final a can be ى
