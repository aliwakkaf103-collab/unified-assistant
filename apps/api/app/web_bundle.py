"""Serve the built pilot UI from the API origin when explicitly enabled."""
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


def mount_web_bundle(app: FastAPI, root: Path) -> None:
    if not (root / "index.html").is_file() or not (root / "assets").is_dir():
        raise RuntimeError("UNIFIED_WEB_DIST must point to a built web bundle")

    app.mount("/assets", StaticFiles(directory=root / "assets"), name="web-assets")
    app.mount("/icons", StaticFiles(directory=root / "icons"), name="web-icons")

    def index():
        # Vite provides the hashed app CSP in the HTML meta tag. Only
        # frame-ancestors must be supplied as a header; the API's strict
        # default-src policy would otherwise stop the web app from booting.
        return FileResponse(root / "index.html", headers={
            "Cache-Control": "no-cache",
            "Content-Security-Policy": "frame-ancestors 'none'",
            "Permissions-Policy": "camera=(), geolocation=(), microphone=(self)",
        })

    for path in ("/", "/index.html", "/register", "/signup", "/status"):
        app.add_api_route(path, index, methods=["GET", "HEAD"], include_in_schema=False)

    def static_document(name: str):
        def get():
            return FileResponse(root / name, headers={"Cache-Control": "no-cache"})
        return get

    for name in ("sw.js", "manifest.webmanifest", "privacy.html", "terms.html"):
        app.add_api_route(f"/{name}", static_document(name), methods=["GET", "HEAD"], include_in_schema=False)
