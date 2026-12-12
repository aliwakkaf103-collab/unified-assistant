from __future__ import annotations

import os
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.router import DEFAULT_MODEL_CATALOG, load_pricing_catalog  # noqa: E402


class TestPricingCatalogBadJson(unittest.TestCase):
    def test_invalid_inputs_fall_back_to_defaults(self):
        for bad in ("{not json", "[{\"provider\": \"x\"}]", "[1, 2]", "[]", "null", "{\"a\": 1}"):
            with patch.dict(os.environ, {"MODEL_PRICING_JSON": bad}):
                self.assertIs(load_pricing_catalog(), DEFAULT_MODEL_CATALOG, bad)

    def test_valid_override_still_used(self):
        raw = '[{"provider":"openai","model_id":"m","quality_tier":2,"cost_per_1k_in_usd":0.1,"cost_per_1k_out_usd":0.2,"avg_latency_ms":5}]'
        with patch.dict(os.environ, {"MODEL_PRICING_JSON": raw}):
            cat = load_pricing_catalog()
        self.assertEqual([m.model_id for m in cat], ["m"])


if __name__ == "__main__":
    unittest.main()
