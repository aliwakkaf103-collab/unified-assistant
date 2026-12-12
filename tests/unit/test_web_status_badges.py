from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


import re


def test_status_badges_use_status_label():
    files = {
        "admin/security/EmailLogPanel.tsx": "<Badge>{m.status}</Badge>",
        "admin/security/IntegrationHealthPanel.tsx": "<Badge>{gmail.status}</Badge>",
        "integrations/IntegrationsPanel.tsx": "<Badge>{String(i.status)}</Badge>",
        "subscriber/SubscriberIntegrationsPage.tsx": '{String(item.status || "")}</Badge>',
        "subscriber/SubscriberMemoryBrowser.tsx": '{String(item.status || "")}</Badge>',
        "subscriber/SubscriberDocumentsList.tsx": '{String(doc.status || "")}</Badge>',
        "subscriber/SubscriberTasksPanel.tsx": '{String(task.status || "")}</Badge>',
    }
    for rel, raw in files.items():
        s = (SRC / rel).read_text()
        assert raw not in s, rel
        assert "statusLabel(t," in s, rel
    h = (SRC / "i18n/statusLabel.ts").read_text()
    t = (SRC / "i18n/translations.ts").read_text()
    for key in set(re.findall(r':\s*"([A-Za-z]+)",?\n', h)):
        assert t.count(f"    {key}:") == 2, key
