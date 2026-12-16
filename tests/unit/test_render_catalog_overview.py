from pathlib import Path

import pytest
from scripts import render_catalog_overview as summary


_ROOT=Path(__file__).resolve().parents[2]/'docs'


def test_current_overview_agrees_with_evidence_and_fixture_totals():
    fixtures=summary.read(_ROOT/'integrations/catalog-local-verification.json')
    name=fixtures['evidence']
    evidence=summary.read(_ROOT/'integrations'/name)
    current=(_ROOT/'CATALOG_RESTORATION.md').read_text(encoding='utf-8')
    assert summary.splice(current,summary.overview(evidence,name,fixtures))==current


def test_splice_preserves_historical_notes_verbatim():
    trailing='\n## Earlier checkpoints\nThis test preserves their old data.\n'
    doc=f'{summary._START}\nold text\n{summary._END}'+trailing
    assert summary.splice(doc,'current text').endswith(summary._END+trailing)
    assert 'old text' not in summary.splice(doc,'current text')


def test_mixed_evidence_and_fixture_versions_are_rejected():
    with pytest.raises(ValueError,match='same saved audit'):
        summary.overview({},'recovery-wave57-evidence.json',{'evidence':'recovery-wave58-evidence.json'})
