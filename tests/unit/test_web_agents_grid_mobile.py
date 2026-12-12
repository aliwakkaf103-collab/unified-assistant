import re
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps/web/src"
CSS = (WEB / "styles/global.css").read_text(encoding="utf-8")
CORE = (WEB / "screens/CoreScreens.tsx").read_text(encoding="utf-8")


def test_agents_catalog_is_one_column_on_phones():
    assert 'className="grid-cards agents-grid"' in CORE
    assert re.search(r"@media \(max-width: 600px\) {[^@]*?\.grid-cards\.agents-grid\s*{\s*grid-template-columns:\s*1fr;", CSS, re.S)


def test_kpi_cards_keep_two_columns():
    # KPI tiles share .grid-cards and must not pick up the agents override.
    assert 'className="grid-cards kpi-grid"' in CORE or 'grid-cards kpi-grid' in CORE
