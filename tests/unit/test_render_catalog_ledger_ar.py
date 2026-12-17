from copy import deepcopy
from pathlib import Path

import pytest
from scripts import render_catalog_ledger_ar as renderer

_ROOT=Path(__file__).resolve().parents[2]/'docs/integrations'


@pytest.fixture
def inputs():
    fixtures=renderer.read(_ROOT/'catalog-local-verification.json')
    name=fixtures['evidence']
    source=renderer.read(_ROOT/'recovery-wave16-evidence.json')['review_checks']['historical_pending_403']
    source['rocket-launches']='https://ll.thespacedevs.com/2.2.0/launch/upcoming/?limit=5'
    return (renderer.read(_ROOT/name),name,fixtures,
            renderer.read(_ROOT/'recovery-wave17-evidence.json'),source)


def test_renderer_is_reproducible(inputs):
    expected=(_ROOT/'RECOVERY_CURRENT_AR.md').read_text(encoding='utf-8')
    assert renderer.render(*inputs)==expected==renderer.render(*deepcopy(inputs))


@pytest.fixture
def synthetic_guard_inputs():
    # Minimal invented inputs to reach the renderer's early safety guards.
    # They are not saved audit evidence and cannot render a complete ledger.
    at='2000-01-01T00:00:00+00:00'
    historical=set(renderer.REPEAT_AR)-renderer.REFERENCE_AR.keys()
    rows=[]
    for slug in sorted(historical | renderer.REFERENCE_AR.keys()):
        _,diagnostic,_=renderer.REPEAT_AR.get(slug,('',None,''))
        rows.append({
            'slug':slug, 'previous_checkpoint':'restored' if slug in historical else 'new',
            'current_upstream_check':'unavailable' if diagnostic else 'verified',
            'diagnostic':dict(zip(('code','http_status'),diagnostic)) if diagnostic else None,
            'verification_run':'inventory_repeat', 'checked_at_utc':at,
        })
    name='recovery-wave0-evidence.json'
    current={
        'upstream_checks':rows, 'historical_pending':[{'slug':slug} for slug in renderer.PENDING_AR],
        'checked_at_utc':at, 'latest_run_mode':'inventory_repeat',
        'checked_example_ids':[row['slug'] for row in rows],
        'mcp_registry_snapshot':{'external_verified':0,'external_activated':0},
        'skills':{'installed_or_executed_from_archive':0},
    }
    return (current,name,{'evidence':name},{},{})


def test_mismatched_diagnostic_stops_old_caveat_from_being_published(synthetic_guard_inputs):
    row=next(r for r in synthetic_guard_inputs[0]['upstream_checks'] if r['slug']=='celestrak-tle')
    row.update(current_upstream_check='unavailable',diagnostic={'code':'http_status','http_status':418})
    with pytest.raises(ValueError,match='changed upstream caveat'):
        renderer.render(*synthetic_guard_inputs)


def test_renderer_does_not_turn_mcp_metadata_into_activation(synthetic_guard_inputs):
    synthetic_guard_inputs[0]['mcp_registry_snapshot']['external_verified']=1
    with pytest.raises(ValueError,match='MCP or archived skill activation'):
        renderer.render(*synthetic_guard_inputs)
