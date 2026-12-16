"""M6: secret-pattern scan over a skill's manifest and description.

Manifests have no code artifact, so this is the one scanner that applies: it refuses a skill that
carries a credential-looking string. It never returns the matched text, only the pattern count.
"""
from __future__ import annotations

import json
from typing import Any

from policies import SECRET_PATTERNS


def scan_manifest_for_secrets(manifest: dict[str, Any], description: str = "") -> dict[str, Any]:
    text = json.dumps(manifest, ensure_ascii=False, sort_keys=True) + "\n" + (description or "")
    hits = sum(1 for p in SECRET_PATTERNS if p.search(text))
    return {"name": "secret_patterns", "applicable": True, "findings": hits, "passed": hits == 0}
