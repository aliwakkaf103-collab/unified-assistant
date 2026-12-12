"""P05 web guard: templates UI wired to the API; strings in both locales; create form uses the template fields."""
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = (ROOT / "apps" / "web" / "src" / "screens" / "CoreScreens.tsx").read_text(encoding="utf-8")
TR = (ROOT / "apps" / "web" / "src" / "i18n" / "translations.ts").read_text(encoding="utf-8")


def test_wiring_and_keys():
    assert '"/task-templates"' in SRC and "/task-templates/${id}" in SRC
    for key in ("templateUse", "templateNone", "templateSave", "templateDelete"):
        assert len(re.findall(rf"\b{key}:", TR)) == 2, key
        assert f't("{key}")' in SRC, key


def test_delete_goes_through_confirm_and_create_uses_template_fields():
    assert "open={deleteTemplateOpen}" in SRC
    assert "task_type: manualType, priority: manualPriority, input: manualInput" in SRC
