"""PWA: manifest, service worker, icons and install prompt structure tests."""
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WEB = ROOT / "apps" / "web"


def test_manifest_installability_fields():
    manifest = json.loads((WEB / "public" / "manifest.webmanifest").read_text())
    assert manifest["name"] == "المساعد"
    assert manifest["short_name"] == "المساعد"
    assert manifest["display"] == "standalone"
    assert manifest["start_url"] == "/"
    assert manifest["scope"] == "/"
    assert manifest["dir"] == "rtl"
    assert manifest["lang"] == "ar"
    # Day theme tokens: --accent / --bg.
    assert manifest["theme_color"] == "#1e3a5f"
    assert manifest["background_color"] == "#f4f5f3"
    purposes = {icon["purpose"] for icon in manifest["icons"]}
    assert "any" in purposes and "maskable" in purposes
    sizes = {icon["sizes"] for icon in manifest["icons"]}
    assert "192x192" in sizes and "512x512" in sizes


def test_icon_files_exist_and_match_declared_sizes():
    from PIL import Image  # Pillow is a repo test dependency.

    expected = {
        "icon-192.png": 192,
        "icon-512.png": 512,
        "icon-maskable-192.png": 192,
        "icon-maskable-512.png": 512,
        "apple-touch-icon-180.png": 180,
    }
    for name, size in expected.items():
        path = WEB / "public" / "icons" / name
        assert path.exists(), name
        with Image.open(path) as img:
            assert img.size == (size, size), name


def test_service_worker_never_caches_api_or_mutations():
    sw = (WEB / "public" / "sw.js").read_text()
    assert 'request.method !== "GET"' in sw
    assert "NEVER_CACHE_PATH" in sw and "/^\\/api\\//" in sw
    # Static shell is cache-first; API is left to the network untouched.
    assert "isStaticAsset" in sw
    assert "clients.claim" in sw


def test_index_html_links_manifest_and_icons():
    html = (WEB / "index.html").read_text()
    assert 'rel="manifest" href="/manifest.webmanifest"' in html
    assert 'name="theme-color" content="#1e3a5f"' in html
    assert "apple-touch-icon-180.png" in html


def test_sw_registered_production_only_and_prompt_hooked():
    register = (WEB / "src" / "pwa" / "registerServiceWorker.ts").read_text()
    assert "import.meta.env.PROD" in register
    assert '"/sw.js"' in register
    prompt = (WEB / "src" / "pwa" / "InstallPrompt.tsx").read_text()
    assert "beforeinstallprompt" in prompt
    assert "appinstalled" in prompt
    main = (WEB / "src" / "main.tsx").read_text()
    assert "registerServiceWorker()" in main
    app = (WEB / "src" / "App.tsx").read_text()
    assert app.count("<PwaInstallPrompt />") == 1


def test_translations_cover_pwa_keys_in_both_langs():
    translations = (WEB / "src" / "i18n" / "translations.ts").read_text()
    for key in ("pwaInstallTitle", "pwaInstallButton", "pwaInstallDismiss"):
        assert translations.count(f"{key}:") == 2, key
