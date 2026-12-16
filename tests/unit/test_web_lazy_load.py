from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps/web/src"


def test_launch_loads_only_core_endpoints_and_screens_load_lazily():
    s = (SRC / "App.tsx").read_text()
    core = s.split("if (core) {")[1].split("for (const name of names)")[0]
    for path in ('apiFetchMe', '"/projects"', '"/conversations?limit=100"', '"/notifications"'):
        assert path in core
    for path in ("/tasks", "/budgets", "/usage", "/soc/assets", "/documents"):
        assert path not in core
    assert "SCREEN_NEEDS" in s and "loadedLazyRef" in s
