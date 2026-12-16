from __future__ import annotations

import sys
import unittest
from pathlib import Path
from unittest.mock import patch

import httpx

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers import embeddings  # noqa: E402


class _Boom:
    def __init__(self, *a, **k):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *a):
        return False

    def post(self, *a, **k):
        raise httpx.ConnectTimeout("timed out talking to https://api.openai.com/v1/embeddings")


class TestOpenAIEmbeddingNetworkErrors(unittest.TestCase):
    def test_network_error_becomes_provider_error_without_url(self):
        with patch.object(embeddings.httpx, "Client", _Boom):
            with self.assertRaises(embeddings.EmbeddingProviderError) as cm:
                embeddings.OpenAIEmbeddingProvider("sk-test").embed_text("hello")
        msg = str(cm.exception)
        self.assertIn("ConnectTimeout", msg)
        self.assertNotIn("https://", msg)
        self.assertNotIn("sk-test", msg)


if __name__ == "__main__":
    unittest.main()
