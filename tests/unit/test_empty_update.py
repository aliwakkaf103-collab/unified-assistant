"""Empty PATCH bodies used to return 200, bump updated_at and write a
misleading "<resource>.updated" audit event while changing nothing. Update
contracts now reject a no-field body (422)."""
from __future__ import annotations

import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "apps/worker", "packages/domain", "packages/contracts", "packages/policies", "packages/providers"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from pydantic import ValidationError  # noqa: E402

from contracts import ContactUpdateRequest, MemoryItemUpdateRequest, ProjectUpdateRequest  # noqa: E402


class TestEmptyUpdate(unittest.TestCase):
    def test_empty_bodies_rejected(self) -> None:
        for model in (ProjectUpdateRequest, ContactUpdateRequest, MemoryItemUpdateRequest):
            with self.assertRaises(ValidationError, msg=model.__name__):
                model()

    def test_partial_updates_accepted(self) -> None:
        ProjectUpdateRequest(name="x")
        ProjectUpdateRequest(status="archived")
        ContactUpdateRequest(notes="n")
        MemoryItemUpdateRequest(confidence=0.5)
        MemoryItemUpdateRequest(resolve_conflict=True)


if __name__ == "__main__":
    unittest.main()
