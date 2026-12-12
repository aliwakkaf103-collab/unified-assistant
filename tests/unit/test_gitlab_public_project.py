import pytest

from app import gitlab_public_project as g, quick_answers


@pytest.fixture(autouse=True)
def clean():
    g._metadata.cache_clear()
    yield
    g._metadata.cache_clear()


def info(**patch):
    return {'id': 3472737, 'name': 'inkscape', 'path_with_namespace': 'inkscape/inkscape', 'visibility': 'public',
            'default_branch': 'master', 'description': 'not displayed'} | patch


def test_project_route_has_fixed_ids_and_safe_fields(monkeypatch):
    calls = []
    monkeypatch.setattr(g.public_provider_http,'get',lambda u,p:calls.append((u,p)) or info())
    r = quick_answers.answer('gitlab public project: inkscape', enable_provider_lookups=True, provider_allowlist=frozenset({'gitlab-public-projects'}))
    assert 'Default branch: master' in r and 'not displayed' not in r
    assert 'الفرع الافتراضي' in g.lookup('مشروع GitLab عام: inkscape')
    assert not g.lookup('gitlab public project: private/test')
    assert calls == [(g._API + '3472737', {})]


@pytest.mark.parametrize('patch', [{'visibility':'private'},{'id':123},{'path_with_namespace':'other/name'},{'name':''}])
def test_missing_wrong_or_private(monkeypatch, patch):
    monkeypatch.setattr(g.public_provider_http,'get',lambda *a:info(**patch))
    assert 'could not be verified' in g.lookup('gitlab public project: inkscape')
