"""B7: WebView logging and permission hygiene (static checks; Kotlin is compiled by the android CI job)."""
import re
from pathlib import Path

ANDROID = Path(__file__).resolve().parents[2] / "apps" / "android" / "app" / "src" / "main"
WEBHOST = (ANDROID / "java/com/a30/executive/WebHost.kt").read_text(encoding="utf-8")
MAIN = (ANDROID / "java/com/a30/executive/MainActivity.kt").read_text(encoding="utf-8")


def test_webview_logs_never_print_raw_urls():
    for line in WEBHOST.splitlines():
        if "Log.w(" in line and "url" in line.lower():
            assert "redactUrl" in line, line.strip()


def test_console_messages_logged_in_debug_only():
    line = next(l for l in WEBHOST.splitlines() if '"console "' in l)
    assert "BuildConfig.DEBUG" in line


def test_microphone_only_granted_to_app_origin():
    body = MAIN[MAIN.index("override fun requestMic"):]
    body = body[: body.index("override fun download")]
    assert "isInApp(request.origin" in body
    assert body.index("isInApp(request.origin") < body.index("request.grant")


def test_webview_file_and_mixed_content_hardening_kept():
    for needle in ("allowFileAccess = false", "allowContentAccess = false", "MIXED_CONTENT_NEVER_ALLOW"):
        assert needle in WEBHOST
    assert re.search(r"setWebContentsDebuggingEnabled\(BuildConfig\.DEBUG\)", WEBHOST)
