"""Deterministic, inert Web assets. No production bundle or third-party code."""
from hashlib import sha256


def asset_path(stem: str, extension: str, content: bytes) -> str:
    return f'/assets/{stem}-{sha256(content).hexdigest()[:16]}.{extension}'


_SCRIPT = b'document.documentElement.dataset.rehearsalScript = "loaded";\n'
_STYLE = b'html { color-scheme: light; font: 16px/1.6 system-ui, sans-serif; } body { max-width: 42rem; margin: 3rem auto; padding: 0 1.5rem; }\n'
SCRIPT_PATH = asset_path('rex-rehearsal', 'js', _SCRIPT)
STYLE_PATH = asset_path('rex-rehearsal', 'css', _STYLE)
ASSETS = {
    SCRIPT_PATH: (_SCRIPT, 'text/javascript'),
    STYLE_PATH: (_STYLE, 'text/css'),
    '/sw.js': (b'/* Inert rehearsal route. No worker registration or handlers. */\n', 'text/javascript'),
}
HTML = f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Rex protected Web rehearsal</title><link rel="stylesheet" href="{STYLE_PATH}">
<script defer src="{SCRIPT_PATH}"></script></head>
<body><main><h1>Rex protected Web rehearsal</h1>
<p>Read-only, synthetic and temporary. This is not the Rex sign-in page or chat app.</p>
<p>The rehearsal checks this page and its static assets, plus the initial startup gates.</p>
</main></body></html>\n'''.encode('utf-8')
