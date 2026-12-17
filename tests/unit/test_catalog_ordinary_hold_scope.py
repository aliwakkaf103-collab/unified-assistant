import json
from pathlib import Path

from app import provider_directory,public_catalog_registry,public_provider_http,quick_answers
from app.catalog_scope_hold import HELD_ORIGINAL_IDS


def test_all_runtime_holds_match_exact_saved_original_reasons():
    evidence=Path(__file__).resolve().parents[2]/'docs/integrations/recovery-wave17-evidence.json'
    pending=json.loads(evidence.read_text())['historical_pending']
    assert HELD_ORIGINAL_IDS=={r['slug'] for r in pending}


def test_public_registry_excludes_all_held_original_ids():
    assert len(HELD_ORIGINAL_IDS)==18
    assert not HELD_ORIGINAL_IDS & {r[0] for r in public_catalog_registry.ROUTES}


def test_even_an_accidentally_added_held_entry_cannot_dispatch_or_show(monkeypatch):
    held=min(HELD_ORIGINAL_IDS)
    def no(*a,**kw):
        raise AssertionError('Held routes cannot dispatch')
    monkeypatch.setattr(public_provider_http,'get',no)
    monkeypatch.setattr(public_catalog_registry,'ROUTES',(*public_catalog_registry.ROUTES,(held,no,'Unapproved name')))
    monkeypatch.setattr(provider_directory,'_EXAMPLES',(*provider_directory._EXAMPLES,(held,'Unapproved name','مثال موقوف','fixture phrase','عبارة تجريبية')))
    assert quick_answers._provider_answer('fixture phrase',frozenset({held})) is None
    assert quick_answers._provider_answer('fixture phrase') is None
    result=provider_directory.lookup(f'public source examples: {held}',True,frozenset({held}))
    assert 'No examples' in result and 'Unapproved name' not in result
