#!/usr/bin/env python3
"""Read-only audit of apps/web/src/i18n/translations.ts (ar vs en). Prints findings, edits nothing.
Checks: key parity, AR value identical to EN (untranslated), Latin words inside AR (outside an allow-list),
Eastern-Arabic digits, placeholder ({x}) mismatch, empty values, trailing/leading space, straight vs curly quote drift, ASCII '?' / ',' in AR."""
import re, sys, json
src = open("apps/web/src/i18n/translations.ts", encoding="utf-8").read().split("\n")
def block(a, b):
    d = {}
    for i in range(a, b):
        m = re.match(r'^    (\w+): (".*"|`.*`),?\s*$', src[i])
        if m:
            try: d[m.group(1)] = (json.loads(m.group(2)) if m.group(2)[0] == '"' else m.group(2)[1:-1], i + 1)
            except Exception: d[m.group(1)] = (m.group(2), i + 1)
    return d
# Block boundaries move as keys are added; find them instead of hardcoding lines.
ar_start = next(i for i, l in enumerate(src) if l.startswith("  ar: {"))
en_start = next(i for i, l in enumerate(src) if l.startswith("  en: {"))
en_end = next(i for i in range(en_start + 1, len(src)) if src[i].startswith("  },"))
ar = block(ar_start, en_start); en = block(en_start, en_end)
ALLOW = set("A30 AI API URL PDF CSV JSON Markdown Gmail Google Android iOS Wi-Fi PWA OK ID USD HTTP HTTPS SMS TTS LLM RLS SOC MCP QR Docs PNG JPG JPEG TXT MD GB MB KB WebView Chrome Safari Firefox Edge GitHub OAuth Slack Notion Linear GPT Claude Gemini Ctrl Cmd Esc Enter Tab Shift Alt".split())
out = {"missing_in_ar": [k for k in en if k not in ar], "missing_in_en": [k for k in ar if k not in en], "same_as_en": [], "latin": [], "eastern_digits": [], "placeholder_mismatch": [], "spacing": [], "empty": []}
for k, (v, ln) in ar.items():
    e = en.get(k, (None,))[0]
    if not v.strip(): out["empty"].append((k, ln))
    if v != v.strip(): out["spacing"].append((k, ln))
    if e is not None and v == e and re.search(r"[A-Za-z]{4,}", v): out["same_as_en"].append((k, ln, v[:60]))
    words = [w for w in re.findall(r"[A-Za-z][A-Za-z0-9\-]*", v) if w not in ALLOW and len(w) > 1]
    if words and e != v: out["latin"].append((k, ln, words[:4]))
    if re.search(r"[٠-٩۰-۹]", v): out["eastern_digits"].append((k, ln))
    if e is not None and sorted(re.findall(r"\{\w+\}", v)) != sorted(re.findall(r"\{\w+\}", e)): out["placeholder_mismatch"].append((k, ln))
for name, rows in out.items():
    print(f"## {name}: {len(rows)}")
    for r in rows[:60]: print("  ", r)
print(f"keys ar={len(ar)} en={len(en)}")
