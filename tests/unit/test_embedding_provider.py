"""Regression test: the default Gemini embedding model must serve new API keys.

Found 2026-12-02: text-embedding-004 returns 404 for new API keys (same
retirement wave as gemini-2.5), which broke every memory-item write in
production. gemini-embedding-001 is verified live at 1536 dimensions.
"""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("packages/providers",):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from providers.embeddings import GeminiEmbeddingProvider  # noqa: E402


class TestGeminiEmbeddingModel(unittest.TestCase):
    def test_default_model_is_verified_live_name(self) -> None:
        provider = GeminiEmbeddingProvider(api_key="dummy")
        # Verified 2026-12-02: gemini-embedding-001 returns 200 with
        # outputDimensionality=1536 on a new free key; text-embedding-004 404s.
        self.assertEqual(provider.model_name, "gemini-embedding-001")
        self.assertNotIn("text-embedding", provider.model_name)

    def test_default_dimensions_match_schema_vector_columns(self) -> None:
        # migrations 0004: memory_items.embedding and document_chunks.embedding are vector(1536).
        provider = GeminiEmbeddingProvider(api_key="dummy")
        self.assertEqual(provider.dimensions, 1536)


if __name__ == "__main__":
    unittest.main()
