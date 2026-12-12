"""B7/N1: production Python dependencies are pinned exactly.

The three runtime images (api, worker, skill_runner) install with
``pip install -r requirements.txt -c requirements-constraints.txt``. These tests fail when
a requirement in requirements.txt loses its exact pin in the constraints file, when a
constraints entry is not an exact ``==`` pin, or when a Dockerfile stops installing under
the constraints file. A dependency bump must be a deliberate, reviewable diff.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
REQ = (ROOT / "requirements.txt").read_text(encoding="utf-8")
CONSTRAINTS = (ROOT / "requirements-constraints.txt").read_text(encoding="utf-8")

_NAME = re.compile(r"^\s*([A-Za-z0-9._-]+)")
_PIN = re.compile(r"^([A-Za-z0-9._-]+)==([^\s;]+)$")


def _norm(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def _requirements_lines(text: str) -> list[str]:
    out = []
    for raw in text.splitlines():
        line = raw.split("#", 1)[0].strip()
        if line:
            out.append(line)
    return out


def _constraint_pins() -> dict[str, str]:
    pins: dict[str, str] = {}
    for line in _requirements_lines(CONSTRAINTS):
        m = _PIN.match(line)
        assert m, f"constraints entry is not an exact pin: {line!r}"
        pins[_norm(m.group(1))] = m.group(2)
    return pins


def test_every_requirement_has_an_exact_pin():
    pins = _constraint_pins()
    missing = []
    for line in _requirements_lines(REQ):
        base = line.split(";", 1)[0].strip()  # drop environment markers
        name_m = _NAME.match(base)
        assert name_m, f"unparseable requirement: {line!r}"
        if _norm(name_m.group(1)) not in pins:
            missing.append(line)
    assert not missing, f"requirements without an exact pin in requirements-constraints.txt: {missing}"


def test_constraints_cover_the_whole_transitive_tree():
    # A constraint that names nothing beyond requirements.txt direct entries is not a real
    # pin file: transitive deps must be pinned too, or they float at build time.
    direct = set()
    for line in _requirements_lines(REQ):
        name_m = _NAME.match(line.split(";", 1)[0].strip())
        if name_m:
            direct.add(_norm(name_m.group(1)))
    pins = _constraint_pins()
    assert len(pins) > len(direct), "constraints pin only direct requirements; transitive deps float"
    assert direct <= set(pins)


def test_dockerfiles_install_under_constraints():
    for name in ("api", "worker", "skill_runner"):
        text = (ROOT / "infra" / "containers" / f"Dockerfile.{name}").read_text(encoding="utf-8")
        assert "requirements-constraints.txt /app/" in text, f"Dockerfile.{name} does not COPY the constraints file"
        install = next(l for l in text.splitlines() if "pip install" in l and "requirements.txt" in l)
        assert "-c /app/requirements-constraints.txt" in install, f"Dockerfile.{name} installs without the constraints file"


def test_ci_installs_run_under_constraints():
    """Every live workflow that pip-installs requirements.txt must add -c
    requirements-constraints.txt, or CI tests a different tree than the images run."""
    repo = next(p for p in ROOT.parents if (p / ".github" / "workflows").is_dir())
    checked = 0
    for wf in sorted((repo / ".github" / "workflows").glob("*.yml")):
        for line in wf.read_text(encoding="utf-8").splitlines():
            if "pip install" in line and "-r requirements.txt" in line:
                checked += 1
                assert "-c requirements-constraints.txt" in line, f"{wf.name} installs without constraints: {line.strip()}"
    assert checked, "no live workflow pip-install found; this guard went blind"
