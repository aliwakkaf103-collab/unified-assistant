import pytest

from app import public_provider_http as transport, quick_answers
from app.verified_source_reply import ProviderReply, ProviderStatus

SLUG = 'france-joconde-dataset-catalog'
_DATASET_ID = '5b448216a3a729752eb11d6f'
_DATASET_SLUG = 'collections-des-musees-de-france-base-joconde'
_ORGANIZATION_SLUG = 'ministere-de-la-culture-et-de-la-communication'
_PUBLISHER = 'Ministère de la Culture'
_REFERENCE = 'https://www.data.gouv.fr/datasets/collections-des-musees-de-france-base-joconde'
_SOURCE = 'https://www.data.gouv.fr/api/1/datasets/collections-des-musees-de-france-base-joconde/'
_TITLE = 'Collections des musées de France : base Joconde'
PHRASES = ('france joconde museum dataset', 'فهرس بيانات متاحف فرنسا جوكوند')


def fixture():
    return {'id': _DATASET_ID, 'slug': _DATASET_SLUG, 'title': _TITLE, 'page': _REFERENCE, 'private': False,
            'organization': {'name': _PUBLISHER, 'slug': _ORGANIZATION_SLUG},
            'resources': [{'title': 'base-joconde.csv', 'type': 'main', 'format': 'csv', 'url': 'https://unrequested.example/opaque'}]}


@pytest.mark.parametrize('phrase', PHRASES)
def test_joconde_only_reads_the_exact_dataset_metadata(monkeypatch, phrase):
    calls = []

    def read(url, params):
        calls.append((url, params))
        return fixture()

    monkeypatch.setattr(transport, 'get', read)
    reply = quick_answers.answer(phrase, enable_provider_lookups=True, provider_allowlist=frozenset({SLUG}))
    assert isinstance(reply, ProviderReply) and reply.provider == 'France Open Data Catalog'
    assert _TITLE in reply and _REFERENCE in reply and 'CSV' in reply and 'unrequested.example' not in reply
    assert calls == [(_SOURCE, {})]


@pytest.mark.parametrize('field,value', [('id', 'wrong'), ('page', 'https://wrong.example/'), ('private', True),
                                          ('organization', {'name': _PUBLISHER}), ('resources', [{'format': 'csv'}])])
def test_joconde_refuses_unverified_metadata(monkeypatch, field, value):
    meta = dict(fixture(), **{field: value})
    monkeypatch.setattr(transport, 'get', lambda *_: meta)
    assert isinstance(quick_answers._provider_answer(PHRASES[0], frozenset({SLUG})), ProviderStatus)


def test_joconde_does_not_accept_search_or_download_parameters(monkeypatch):
    def forbidden(*_, **__):
        raise AssertionError('unexpected provider request')
    monkeypatch.setattr(transport.httpx, 'stream', forbidden)
    for url, params, error in [(_SOURCE, {'q': 'fixture'}, 'query_rejected'),
                               (_SOURCE.replace(_DATASET_SLUG, 'unreviewed'), {}, 'path_rejected')]:
        with pytest.raises(transport.ProviderReadError) as exc:
            transport.get(url, params)
        assert exc.value.code == error
    assert quick_answers._provider_answer('joconde lookup my account', frozenset({SLUG})) is None
    assert quick_answers._provider_answer(PHRASES[0], frozenset({'unreviewed'})) is None
