"""My Space accordion: collapsed-sections structure tests (Ali's 51472114)."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web" / "src"


def test_collapsible_section_is_collapsed_by_default_and_lazy():
    section = (WEB / "subscriber" / "CollapsibleSection.tsx").read_text()
    assert "useState(false)" in section  # expanded starts false
    assert "aria-expanded" in section
    # Body mounts lazily on first expand and stays mounted afterwards.
    assert "setMounted(true)" in section
    assert "hidden={!expanded}" in section


def test_registry_wraps_every_panel_in_a_section_with_title():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    panels = [
        "SubscriberTasksPanel",
        "SubscriberBudgetCard",
        "SubscriberMemoryBrowser",
        "SubscriberDocumentsList",
        "SubscriberContactsPanel",
        "SubscriberIntegrationsPage",
        "SubscriberNotificationsCenter",
        "SubscriberUsageChart",
        "SubscriberAgentsList",
        "SubscriberProfileSettings",
        "SubscriberDataExport",
        "SubscriberChangelog",
    ]
    assert registry.count("<CollapsibleSection") == len(panels)
    for panel in panels:
        assert f"<{panel} />" in registry, panel
    for key in (
        "subTasksTitle",
        "subBudgetTitle",
        "subMemoryTitle",
        "subDocsTitle",
        "subIntegrationsTitle",
        "subNotificationsTitle",
        "subUsageTitle",
        "subAgentsTitle",
        "subProfileTitle",
        "subExportTitle",
    ):
        assert key in registry, key


def test_panels_no_longer_render_duplicate_card_titles():
    for panel_file in (WEB / "subscriber").glob("Subscriber*.tsx"):
        text = panel_file.read_text()
        assert 'title={t("sub' not in text, panel_file.name


def test_header_summaries_are_cheap_readonly_fetches():
    registry = (WEB / "subscriber" / "index.tsx").read_text()
    assert "loadSummary" in registry
    # Summaries only read; no mutations on page load.
    for verb in ('method: "POST"', 'method: "PUT"', 'method: "PATCH"', 'method: "DELETE"'):
        assert verb not in registry, verb
