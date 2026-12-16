from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_table_scrolls_inside_wrapper():
    s = (SRC / "admin/security/IntegrationHealthPanel.tsx").read_text()
    i = s.index("<table>")
    assert s[:i].rstrip().endswith('<div className="table-wrap">')
    assert "</table>\n      </div>" in s
