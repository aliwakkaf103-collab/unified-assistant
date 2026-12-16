"""B7/N3+N4: Android release hardening (static checks; Kotlin is compiled by the android CI job).

N3: cleartext HTTP for the emulator loopback must live in the debug overlay only, never in
    the release (src/main) network security config.
N4: DownloadBridge.save must reject oversized base64 payloads before decoding, so a page
    cannot OOM the app through the JavascriptInterface bridge.
"""
from pathlib import Path

APP = Path(__file__).resolve().parents[2] / "apps" / "android" / "app"
MAIN_CFG = (APP / "src/main/res/xml/network_security_config.xml").read_text(encoding="utf-8")
DEBUG_CFG_PATH = APP / "src/debug/res/xml/network_security_config.xml"
WEBHOST = (APP / "src/main/java/com/a30/executive/WebHost.kt").read_text(encoding="utf-8")
MANIFEST = (APP / "src/main/AndroidManifest.xml").read_text(encoding="utf-8")


def test_release_network_config_allows_no_cleartext():
    assert 'cleartextTrafficPermitted="true"' not in MAIN_CFG
    assert 'cleartextTrafficPermitted="false"' in MAIN_CFG
    for host in ("10.0.2.2", "localhost", "127.0.0.1"):
        assert host not in MAIN_CFG, f"release config still whitelists {host}"


def test_debug_overlay_keeps_emulator_cleartext():
    assert DEBUG_CFG_PATH.exists(), "debug overlay missing; emulator dev builds would break"
    text = DEBUG_CFG_PATH.read_text(encoding="utf-8")
    assert 'cleartextTrafficPermitted="true"' in text
    assert "10.0.2.2" in text


def test_manifest_still_points_at_network_security_config():
    assert 'android:networkSecurityConfig="@xml/network_security_config"' in MANIFEST


def test_download_bridge_caps_payload_before_decoding():
    body = WEBHOST[WEBHOST.index("class DownloadBridge"):]
    body = body[: body.index("private fun write")]
    assert "MAX_DOWNLOAD_BASE64_CHARS" in body
    assert "tooLarge" in body
    # The size check must happen before Base64.decode allocates the output buffer.
    assert body.index("MAX_DOWNLOAD_BASE64_CHARS") < body.index("Base64.decode")
    assert body.index("tooLarge") < body.index("Base64.decode")


def test_download_bridge_cap_is_bounded():
    body = WEBHOST[WEBHOST.index("companion object"):]
    body = body[: body.index("private fun write") if "private fun write" in body else len(body)]
    assert "MAX_DOWNLOAD_BYTES = 64 * 1024 * 1024" in body
