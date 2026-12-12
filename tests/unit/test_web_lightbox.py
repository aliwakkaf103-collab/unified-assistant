"""Track (o): image attachment lightbox structure tests."""
from pathlib import Path

WEB = Path(__file__).resolve().parents[2] / "apps" / "web" / "src"


def test_lightbox_component_present():
    tsx = (WEB / "attachments" / "MessageAttachments.tsx").read_text(encoding="utf-8")
    assert "function ImageLightbox" in tsx
    assert 'role="dialog"' in tsx
    assert 'aria-modal="true"' in tsx


def test_lightbox_close_paths():
    tsx = (WEB / "attachments" / "MessageAttachments.tsx").read_text(encoding="utf-8")
    assert 'e.key === "Escape"' in tsx
    assert "onClick={onClose}" in tsx  # backdrop + close button
    assert 'document.body.style.overflow = "hidden"' in tsx
    assert "closeRef.current?.focus()" in tsx


def test_thumbnail_is_button_with_label():
    tsx = (WEB / "attachments" / "MessageAttachments.tsx").read_text(encoding="utf-8")
    assert 'aria-label={t("viewImage")}' in tsx
    assert "target=\"_blank\"" not in tsx  # replaced by in-app viewer


def test_i18n_keys_in_both_locales():
    t = (WEB / "i18n" / "translations.ts").read_text(encoding="utf-8")
    for key in ["viewImage", "closeLightbox"]:
        assert t.count(key + ":") == 2, f"{key} must exist in both ar and en blocks"


def test_styles_present():
    css = (WEB / "styles" / "global.css").read_text(encoding="utf-8")
    for sel in [".lightbox-backdrop", ".lightbox-img", ".lightbox-close"]:
        assert sel in css
