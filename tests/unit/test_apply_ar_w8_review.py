"""The Wave 8 review applier matches the live translations and edits only what Ali approves."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "scripts"))
import apply_ar_w8_review as mod  # noqa: E402

DOC = mod.DOC.read_text(encoding="utf-8")
TS = mod.TRANSLATIONS.read_text(encoding="utf-8")


_APPLIED = 'w8NotFoundTitle: "الصفحة مش موجودة"' in TS


@unittest.skipIf(_APPLIED, "Wave 8 review already applied to translations.ts (muse/w8-confirm-list)")
class TestApplyArW8(unittest.TestCase):
    def test_doc_has_49_rows_and_all_match_current_translations(self):
        self.assertEqual(len(mod.parse_rows(DOC)), 49)
        new, applied, problems = mod.apply(DOC, TS, set())
        self.assertEqual(problems, [])
        self.assertEqual(len(applied), 49)
        self.assertNotEqual(new, TS)

    def test_skip_leaves_key_untouched_and_en_block_unchanged(self):
        new, applied, problems = mod.apply(DOC, TS, {"w8Print"})
        self.assertEqual(problems, [])
        self.assertEqual(len(applied), 48)
        self.assertIn('w8Print: "طباعة هذه الصفحة"', new)
        self.assertEqual(new[new.index("\n  en: {"):], TS[TS.index("\n  en: {"):])

    def test_applied_values_present_and_tokens_preserved(self):
        new, _, _ = mod.apply(DOC, TS, set())
        self.assertIn('w8OnbProgress: "خلّصت {done} من {total}"', new)
        self.assertIn('w8RiDone: "خلصت إعادة الفهرسة ({n} مقطع)."', new)

    def test_edited_since_is_reported_not_overwritten(self):
        changed = TS.replace('w8Print: "طباعة هذه الصفحة"', 'w8Print: "اطبع"')
        _, applied, problems = mod.apply(DOC, changed, set())
        self.assertEqual(len(applied), 48)
        self.assertEqual(len(problems), 1)
        self.assertIn("w8Print", problems[0])


if __name__ == "__main__":
    unittest.main()
