"""Wave 8 web guards: wiring stays minimal in shared files, strings exist in both locales, print CSS strips the chrome."""
import re
from pathlib import Path

SRC = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"
APP = (SRC / "App.tsx").read_text(encoding="utf-8")
MAIN = (SRC / "main.tsx").read_text(encoding="utf-8")
TR = (SRC / "i18n" / "translations.ts").read_text(encoding="utf-8")
CSS = (SRC / "styles" / "wave8.css").read_text(encoding="utf-8")
W8 = sorted((SRC / "wave8").glob("*.tsx"))


def test_shared_files_get_one_import_and_the_three_mounts():
    assert APP.count('from "./wave8/Wave8"') == 1
    for tag in ("<Wave8Top ", "<Wave8Extras ", "<Wave8Global "):
        assert APP.count(tag) == 1, tag
    assert 'import "./styles/wave8.css"' in MAIN and "<Wave8Root />" in MAIN


def test_every_t_key_used_in_wave8_exists_in_both_locales():
    used = set()
    for f in W8:
        used |= set(re.findall(r'\bt\("(\w+)"\)', f.read_text(encoding="utf-8")))
        used |= set(re.findall(r'"(w8[A-Za-z]+)"', f.read_text(encoding="utf-8")))
    assert any(k.startswith("w8") for k in used)
    for k in used:
        assert len(re.findall(rf"\b{k}:", TR)) == 2, k


def test_wave8_translation_block_is_one_block_per_locale():
    ar_end = TR.index("\n  en: {")
    assert TR[:ar_end].count("// Wave 8") == 1 and TR[ar_end:].count("// Wave 8") == 1
    assert TR[:ar_end].count("w8Print:") == 1 and TR[ar_end:].count("w8Print:") == 1


def test_print_css_hides_chrome_and_keeps_content_flowing():
    block = CSS[CSS.index("@media print"):]
    for sel in (".topbar", ".sidebar", ".bottom-tabs", ".w8-fab", "button"):
        assert sel in block, sel
    assert "overflow: visible" in block and "break-inside: avoid" in block
    assert "display: table-header-group" in block


def test_global_css_untouched_last_rule_marker_still_w09():
    g = (SRC / "styles" / "global.css").read_text(encoding="utf-8")
    assert g.rstrip().endswith("}") and "/* W09:" in g
