"""Fixed public Arabic-language learning references. No corpus query or user text transfer."""
from __future__ import annotations

from app.catalog_static_page import fixed_document_reference


def byu_arabic_corpus_reference(text: str) -> str | None:
    return fixed_document_reference(text,r'(byu arabic corpus reference|مرجع مدونة العربية في جامعة بريغهام يونغ)',
                                    'https://arabicorpus.byu.edu/','Arabic Corpus Tool','Arabic Corpus Tool (Brigham Young University)')


def aljazeera_arabic_grammar_reference(text: str) -> str | None:
    url='https://learning.aljazeera.net/ar/grammar'
    return fixed_document_reference(text,r'(al jazeera arabic grammar reference|مرجع قواعد العربية على موقع تعلم العربية)',url,
                                    'قواعد | تعلم العربية','قواعد (تعلم العربية)',expected_og_url=url)


def siwar_arabic_lexicon_reference(text: str) -> str | None:
    url='https://ksaa.gov.sa/en/initiatives/50916-SIWAR-Linguistic-Lexicon-Platform'
    return fixed_document_reference(text,r'(siwar arabic lexicon reference|مرجع منصة سوار للمعاجم)',url,
                                    '(SIWAR) Linguistic Lexicon Platform','منصة سوار للمعاجم (SIWAR Linguistic Lexicon Platform)',expected_og_url=url)


ROUTES=(
    ('byu-arabic-corpus-reference',byu_arabic_corpus_reference,'Brigham Young University Arabic Corpus'),
    ('aljazeera-arabic-grammar-reference',aljazeera_arabic_grammar_reference,'Al Jazeera Learning Arabic'),
    ('siwar-arabic-lexicon-reference',siwar_arabic_lexicon_reference,'King Salman Global Academy for Arabic Language'),
)
