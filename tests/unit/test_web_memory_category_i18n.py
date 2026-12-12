from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_memory_category_badge_localized():
    """List badges showed the raw English category ('fact', 'preference'...)
    while the form's <select> already localized the same values."""
    s = (SRC / "screens/KnowledgeAndGovernanceScreens.tsx").read_text()
    assert "MEMORY_CATEGORY_KEYS" in s
    assert '<Badge>{String(m.category || m.memory_type)}</Badge>' not in s
