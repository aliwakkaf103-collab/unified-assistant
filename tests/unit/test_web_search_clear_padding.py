"""Track (au): search input leaves room for the clear button; native cancel hidden."""
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CSS = (ROOT / "apps/web/src/styles/global.css").read_text()


def test_search_input_padded_for_clear_button():
    block = CSS.split(".conv-search-wrap .conv-search {", 1)[1].split("}", 1)[0]
    assert "padding-inline-end: 34px" in block


def test_native_search_cancel_hidden():
    assert "input[type=\"search\"]::-webkit-search-cancel-button" in CSS
    block = CSS.split("::-webkit-search-cancel-button", 1)[1].split("}", 1)[0]
    assert "appearance: none" in block
