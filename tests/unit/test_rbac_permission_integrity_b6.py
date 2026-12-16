"""RBAC table integrity. A typo in a route's require_perm("...") string would make that
route 403 for every non-owner forever; a stale grant is dead policy. Neither was checked."""
from __future__ import annotations

import re
import sys
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
for pkg in ("apps/api", "packages/domain", "packages/policies"):
    p = str(ROOT_DIR / pkg)
    if p not in sys.path:
        sys.path.insert(0, p)

from domain import Role  # noqa: E402
from policies import ROLE_PERMISSIONS, has_permission  # noqa: E402

APP_DIR = ROOT_DIR / "apps/api/app"
# Routes live in main.py plus the extracted *_api.py route-group modules.
MAIN_SRC = "\n".join(
    p.read_text(encoding="utf-8") for p in sorted(APP_DIR.glob("*_api.py")) + [APP_DIR / "main.py"]
)
ROUTE_PERMS = set(re.findall(r'require_perm\("([^"]+)"\)', MAIN_SRC))
GRANTED = set().union(*ROLE_PERMISSIONS.values()) - {"*"}


class TestRbacIntegrity(unittest.TestCase):
    def test_every_role_has_an_entry(self) -> None:
        self.assertEqual(set(ROLE_PERMISSIONS), set(Role))

    def test_routes_only_require_permissions_that_exist_in_the_table(self) -> None:
        self.assertGreater(len(ROUTE_PERMS), 20)
        self.assertEqual(ROUTE_PERMS - GRANTED, set(), "route requires a permission no role is granted (typo?)")

    def test_no_dead_grants(self) -> None:
        self.assertEqual(GRANTED - ROUTE_PERMS, set(), "permission granted but no route checks it")

    def test_admin_can_reach_every_route_permission(self) -> None:
        missing = {p for p in ROUTE_PERMS if not has_permission(Role.ADMIN, p)}
        self.assertEqual(missing, set())

    def test_owner_wildcard_and_unknown_role_denied(self) -> None:
        self.assertTrue(has_permission(Role.OWNER, "anything:at-all"))
        self.assertFalse(has_permission("not-a-role", "task:read"))  # type: ignore[arg-type]

    def test_write_implies_read_for_each_resource(self) -> None:
        for role, perms in ROLE_PERMISSIONS.items():
            if "*" in perms:
                continue
            for p in perms:
                resource, _, action = p.partition(":")
                if action in ("write", "delete", "approve", "respond"):
                    # budgets are read through usage:read, so budget:write pairs with that
                    reader = "usage:read" if resource == "budget" else f"{resource}:read"
                    self.assertIn(reader, perms, f"{role.value} has {p} without {reader}")

    def test_least_privilege_boundaries(self) -> None:
        sensitive = {"agent:approve", "memory:approve", "memory:delete", "skill:approve", "soc:write", "soc:respond",
                     "integration:write", "audit:read", "project:write"}
        self.assertEqual(sensitive & ROLE_PERMISSIONS[Role.MEMBER], set())
        for p in ("agent:approve", "skill:approve", "memory:delete", "integration:write", "soc:respond"):
            self.assertFalse(has_permission(Role.DEVELOPER, p), p)
        for p in ("project:write", "task:write", "memory:write", "skill:write", "integration:write", "agent:write"):
            self.assertFalse(has_permission(Role.REVIEWER, p), p)
        self.assertTrue(has_permission(Role.REVIEWER, "approval:decide"))
        self.assertFalse(has_permission(Role.OPERATOR, "memory:approve"))


if __name__ == "__main__":
    unittest.main()
