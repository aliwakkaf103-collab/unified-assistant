import pytest

from app import cleveland_art as c, quick_answers


@pytest.fixture(autouse=True)
def cache():
    c._record.cache_clear()
    yield
    c._record.cache_clear()


def row(**overrides):
    return {'accession_number': '1947.207', 'share_license_status': 'CC0', 'title': 'Portrait of Isabella Brant',
            'creation_date': 'c. 1620–25', 'images': {'web': 'not displayed'}} | overrides


def test_exact_accession_and_no_images(monkeypatch):
    calls = []
    monkeypatch.setattr(c.public_provider_http, 'get', lambda u, p: calls.append((u,p)) or {'data': [row()]})
    r = quick_answers.answer('cma accession: 1947.207', enable_provider_lookups=True, provider_allowlist=frozenset({'cleveland-art'}))
    assert 'Portrait of Isabella Brant | c. 1620' in r and 'not displayed' not in r
    assert 'المصدر' in c.lookup('قطعة متحف كليفلاند: 1947.207')
    assert c.lookup('cma accession: 1947.207&cc0=0') is None
    assert calls == [(c._API, {'accession_number': '1947.207', 'limit': 2, 'cc0': 1})]


@pytest.mark.parametrize('rows', [[], [row(), row()], [row(share_license_status='restricted')], [row(accession_number='1947.999')]])
def test_missing_duplicate_or_not_cc0(monkeypatch, rows):
    monkeypatch.setattr(c.public_provider_http, 'get', lambda u,p: {'data': rows})
    assert 'could not be verified' in c.lookup('cma accession: 1947.207')
