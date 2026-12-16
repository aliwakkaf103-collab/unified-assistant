"""Task-run step rows must be keyed by their stable step_id, not array index.

Index keys on a live-updating list make React reuse the wrong row DOM/state
when steps stream in or reorder; every step carries a unique step_id.
"""

from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "apps" / "web" / "src" / "screens" / "CoreScreens.tsx"


def test_task_steps_use_stable_step_id_key():
    src = SRC.read_text(encoding="utf-8")
    assert "steps.map((st, i)" not in src, "task steps still mapped with an index parameter"
    assert 'key={String(st.step_id)}' in src
