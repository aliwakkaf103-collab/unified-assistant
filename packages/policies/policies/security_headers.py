"""I02 Security headers review: the headers the API and web app should send, and a checker.

Pure function over a header mapping so it can run against a TestClient response
or a live URL's headers.
"""

from __future__ import annotations

from typing import Mapping

# header -> (check name, predicate over lowercase value)
REQUIRED = {
    "x-content-type-options": ("nosniff", lambda v: v.strip() == "nosniff"),
    "x-frame-options": ("DENY or SAMEORIGIN", lambda v: v.strip().upper() in {"DENY", "SAMEORIGIN"}),
    "referrer-policy": ("strict referrer policy", lambda v: v.strip() in {"no-referrer", "strict-origin-when-cross-origin", "same-origin", "strict-origin"}),
    "strict-transport-security": ("max-age >= 6 months", lambda v: "max-age=" in v and int(v.split("max-age=")[1].split(";")[0].strip() or 0) >= 15552000),
    "content-security-policy": ("has default-src or frame-ancestors", lambda v: "default-src" in v or "frame-ancestors" in v),
}


def review_headers(headers: Mapping[str, str], *, is_https: bool = True) -> dict[str, list[str]]:
    lower = {k.lower(): str(v) for k, v in headers.items()}
    missing, weak = [], []
    for name, (_, ok) in REQUIRED.items():
        if name == "strict-transport-security" and not is_https:
            continue
        if name not in lower:
            missing.append(name)
            continue
        try:
            if not ok(lower[name].lower()):
                weak.append(name)
        except ValueError:
            weak.append(name)
    return {"missing": sorted(missing), "weak": sorted(weak)}
