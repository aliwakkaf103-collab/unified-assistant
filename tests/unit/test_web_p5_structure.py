from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[2]
WEB_SRC = ROOT_DIR / "apps" / "web" / "src"


class TestWebDashboardP5Structure(unittest.TestCase):
    def test_01_arabic_and_english_translation_keys_are_100_percent_symmetric(self) -> None:
        ts_src = (WEB_SRC / "i18n" / "translations.ts").read_text(encoding="utf-8")
        ar_block = ts_src.split("ar: {", 1)[1].split("en: {", 1)[0]
        en_block = ts_src.split("en: {", 1)[1]
        ar_keys = set(re.findall(r"^\s*([a-zA-Z0-9_]+):", ar_block, re.M))
        en_keys = set(re.findall(r"^\s*([a-zA-Z0-9_]+):", en_block, re.M))
        self.assertGreater(len(ar_keys), 50)
        self.assertEqual(ar_keys, en_keys, f"Mismatched keys: {ar_keys ^ en_keys}")

    def test_02_strict_security_hygiene_across_all_ts_files(self) -> None:
        for file_path in WEB_SRC.rglob("*.ts*"):
            content = file_path.read_text(encoding="utf-8")
            self.assertNotIn("dangerouslySetInnerHTML", content, f"Unsafe HTML injection in {file_path}")
            self.assertNotIn("Admin123!", content, f"Hardcoded password in {file_path}")
            self.assertNotIn("owner@ai-platform.local", content, f"Hardcoded email in {file_path}")
            self.assertNotIn("ai_token", content, f"Forbidden token storage in {file_path}")
            self.assertIsNone(re.search(r":\s*any\b", content), f"Forbidden TypeScript 'any' in {file_path}")

    def test_03_every_api_path_used_in_web_exists_in_openapi_yaml(self) -> None:
        openapi_text = (ROOT_DIR / "openapi.yaml").read_text(encoding="utf-8")
        used_paths: set[str] = set()
        fixture_path = "/conversations/{id}/local-draft-review/{id}"
        fixture_calls: set[Path] = set()
        for file_path in WEB_SRC.rglob("*.ts*"):
            content = file_path.read_text(encoding="utf-8")
            for match in re.findall(r'apiFetch(?:<[^>]+>)?\(["`]([^"`?]+)', content):
                # Normalize template ${...} to wildcard match against OpenAPI path segments
                normalized = re.sub(r"\$\{[^}]+\}", "{id}", match)
                if normalized == fixture_path:
                    fixture_calls.add(file_path.relative_to(WEB_SRC))
                else:
                    used_paths.add(normalized)

        # The only off-contract client call belongs to the explicit local rehearsal UI.
        self.assertEqual(fixture_calls, {Path("screens/LocalDraftReviewAction.tsx")})
        fixture_pattern = re.escape(f"/api/v1{fixture_path}").replace(r"\{id\}", r"\{[^}]+\}")
        self.assertNotRegex(openapi_text, fixture_pattern)
        self.assertGreaterEqual(len(used_paths), 15)
        for p in used_paths:
            pattern = re.escape(f"/api/v1{p}").replace(r"\{id\}", r"\{[^}]+\}")
            self.assertRegex(openapi_text, pattern, f"Frontend calls /api/v1{p} which is missing from openapi.yaml")


if __name__ == "__main__":
    unittest.main()
