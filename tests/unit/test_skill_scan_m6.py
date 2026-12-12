"""M6: secret-pattern scanner for skill manifests."""
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)
from app.skill_scan import scan_manifest_for_secrets  # noqa: E402


def test_clean_manifest_passes():
    r = scan_manifest_for_secrets({"name": "x", "steps": ["read"]}, "plain text")
    assert r["passed"] and r["findings"] == 0


def test_secret_like_string_fails_without_echo():
    r = scan_manifest_for_secrets({"note": "ghp_" + "a" * 30}, "")
    assert not r["passed"] and r["findings"] >= 1
    assert "ghp_" not in str(r)
