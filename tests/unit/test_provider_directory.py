from app import quick_answers
from app import provider_directory as d
from app.verified_source_reply import ProviderReply


def test_only_enabled_examples_and_no_outbound(monkeypatch):
    def forbidden(*args):
        raise AssertionError('directory should not contact a provider')
    monkeypatch.setattr(quick_answers, '_provider_answer', forbidden)
    r = quick_answers.answer('public source examples',enable_provider_lookups=True,provider_allowlist=frozenset({'france-commune','nasa-power-solar'}))
    assert 'fr commune: 69123' in r and 'solar history: damascus 2024-05' in r
    assert 'frankfurter' not in r and 'Crossref' not in r
    assert not isinstance(r,ProviderReply)


def test_disabled_empty_and_unlisted():
    settings = frozenset({'france-commune'})
    assert 'No public-source' in d.lookup('public source examples',False,settings)
    assert 'No public-source' in d.lookup('public source examples',True,frozenset())
    assert 'No examples' in d.lookup('public source examples',True,frozenset({'unlisted'}))
    assert 'بلدية فرنسية: 69123' in d.lookup('أمثلة مصادر عامة؟',True,settings)
    assert d.lookup('show me what public data means',True,settings) is None


def test_all_new_bilingual_examples_match_their_own_allowlisted_route(monkeypatch):
    from app import new_catalog_examples,public_provider_http
    from app.verified_source_reply import ProviderStatus
    calls=[]

    def fixtures_only(url,params,**kwargs):
        calls.append((url,params))
        raise ValueError('Synthetic provider lookup stub.')

    monkeypatch.setattr(public_provider_http,'get',fixtures_only)
    for slug,_en,_ar,english,arabic in new_catalog_examples.EXAMPLES:
        for phrase in (english,arabic):
            calls.clear()
            assert quick_answers._provider_answer(phrase,frozenset({'excluded'})) is None and not calls, (slug,phrase)
            result=quick_answers._provider_answer(phrase,frozenset({slug}))
            assert isinstance(result,ProviderStatus) and len(calls)==1, (slug,phrase)


def test_pagination_and_exact_enabled_selector_remain_offline(monkeypatch):
    from app import new_catalog_examples
    def forbidden(*_):
        raise AssertionError('directory must never contact a source')
    monkeypatch.setattr(quick_answers,'_provider_answer',forbidden)
    choices=frozenset(row[0] for row in new_catalog_examples.EXAMPLES)
    page1=quick_answers.answer('أمثلة مصادر عامة',enable_provider_lookups=True,provider_allowlist=choices)
    page2=quick_answers.answer('أمثلة مصادر عامة 2',enable_provider_lookups=True,provider_allowlist=choices)
    assert 'الصفحة التالية: أمثلة مصادر عامة 2' in page1 and 'فائدة سيليك اليومية' in page1
    assert 'فائدة سيليك اليومية' not in page2 and 'رصد طقس تورونتو الكندي' in page2
    out=quick_answers.answer('أمثلة مصادر عامة: swh-scipy-origin',enable_provider_lookups=True,provider_allowlist=frozenset({'swh-scipy-origin'}))
    assert 'سجل أصل ساي باي بأرشيف البرمجيات' in out and 'فائدة سيليك اليومية' not in out
    assert 'ما في صفحة' in d.lookup('أمثلة مصادر عامة 90', True, choices)


def test_disabled_or_excluded_examples_do_not_reveal_details():
    some=frozenset({'un-sdg-goal'})
    assert 'No public-source' in d.lookup('public source examples: un-sdg-goal',False,some)
    assert 'mathworld' not in d.lookup('public source examples: mathworld-pythagorean-title',True,some).lower()
    assert 'Use an enabled source ID' in d.lookup('public source examples: un-sdg-goal and all other sites',True,some)
    assert 'اكتب معرّف' in d.lookup('أمثلة مصادر عامة: ' + 'نص خاص طويل '*20,True,some)


def test_natural_arabic_navigation_and_native_digits_do_not_fetch(monkeypatch):
    from app import new_catalog_examples
    def forbidden(*args):
        raise AssertionError('directory should not contact a provider')
    monkeypatch.setattr(quick_answers,'_provider_answer',forbidden)
    allowed=frozenset(row[0] for row in new_catalog_examples.EXAMPLES[:8])
    kwargs=dict(enable_provider_lookups=True,provider_allowlist=allowed)
    page1=quick_answers.answer('شو المصادر العامة المتاحة؟',**kwargs)
    page2=quick_answers.answer('شو في أمثلة للمصادر العامة ٢؟',**kwargs)
    assert '(1/2)' in page1 and '[boc-usd-cad]' in page1
    assert '(2/2)' in page2 and '[boc-usd-cad]' not in page2
    assert d.lookup('وين أمثلة المصادر العامة ۲؟',True,allowed)==page2
    assert 'معرّف المصدر' in page1 and 'قائمة خاصة' not in page1


def test_english_discovery_displays_only_allowed_ids():
    allowed=frozenset({'louvre-arch-tile-record'})
    result=d.lookup('What public sources can I use?',True,allowed)
    assert '[louvre-arch-tile-record]' in result and 'SOURCE-ID' in result
    assert 'boc-usd-cad' not in result and 'historical' not in result
    chosen=d.lookup('show public source examples: louvre-arch-tile-record',True,allowed)
    assert '[louvre-arch-tile-record]' in chosen and 'SOURCE-ID' not in chosen
    assert d.lookup('tell me about public sources without opening anything',True,allowed) is None


def test_restored_directory_is_separate_and_has_only_enabled_examples(monkeypatch):
    def forbidden(*_):
        raise AssertionError('restored directory made an external call')
    monkeypatch.setattr(quick_answers,'_provider_answer',forbidden)
    ids=frozenset({'english-dictionary','coinbase-spot','paris-lending-library-catalog','rocket-launches'})
    opts=dict(enable_provider_lookups=True,provider_allowlist=ids)
    result=quick_answers.answer('شو أمثلة المصادر اللي رجعت؟',**opts)
    assert 'تعريف كلمة: serendipity' in result and 'btc price' in result and 'بالإنكليزي' in result
    assert '[paris-lending-library-catalog]' not in result and 'rocket-launches' not in result
    selected=quick_answers.answer('restored source examples: english-dictionary',**opts)
    assert '[english-dictionary]' in selected and '[coinbase-spot]' not in selected
    assert quick_answers.answer('restored source examples: rocket-launches',**opts)=='No examples are listed for the public sources currently enabled.'


def test_historical_directory_examples_preserve_original_audit_phrases():
    from app import historical_catalog_examples
    rows=d._restored_examples()
    assert len(rows)==82 and {row[0]:row[3] for row in rows}==historical_catalog_examples.HISTORICAL_EXAMPLES
