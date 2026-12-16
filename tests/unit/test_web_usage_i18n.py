from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_usage_table_localized():
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    for bad in ("<th>Model</th>", "<th>Tokens In/Out</th>", 'data-label="Model"', 'data-label="Cost"', 'data-label="Tokens"'):
        assert bad not in s
    t = (SRC / "i18n/translations.ts").read_text()
    assert t.count("usageColModel:") == 2
