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


def test_mismatched_diagnostic_stops_old_caveat_from_being_published(inputs):
    row=next(r for r in inputs[0]['upstream_checks'] if r['slug']=='celestrak-tle')
    row.update(current_upstream_check='unavailable',diagnostic={'code':'http_status','http_status':418})
    with pytest.raises(ValueError,match='changed upstream caveat'):
        renderer.render(*inputs)


def test_renderer_does_not_turn_mcp_metadata_into_activation(inputs):
    inputs[0]['mcp_registry_snapshot']['external_verified']=1
    with pytest.raises(ValueError,match='MCP or archived skill activation'):
        renderer.render(*inputs)
