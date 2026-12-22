"""Serve the built dashboard from the API process (STATIC_DIR), so one server is enough."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from starlette.exceptions import HTTPException
from starlette.staticfiles import StaticFiles

HEADERS = {"X-Content-Type-Options": "nosniff", "X-Frame-Options": "DENY",
           "Referrer-Policy": "strict-origin-when-cross-origin"}


class Dashboard(StaticFiles):
    async def get_response(self, path, scope):
        name = path.replace("\\", "/")
        try:
            response = await super().get_response(path, scope)
        except HTTPException as exc:
            # Page addresses such as /scanner are handled by the dashboard itself.
            if exc.status_code != 404 or name.startswith(("api/", "assets/")):
                raise
            response = await super().get_response("index.html", scope)
        # Built assets have a hash in their name; everything else must be checked for updates.
        response.headers["Cache-Control"] = (
            "public, max-age=31536000, immutable" if name.startswith("assets/") else "no-cache")
        response.headers.update(HEADERS)
        return response


def mount_dashboard(app: FastAPI, directory: str) -> None:
    if not (Path(directory) / "index.html").is_file():
        raise RuntimeError(f"STATIC_DIR has no index.html: {directory}. Build the dashboard first (npm run build in apps/web).")
    app.mount("/", Dashboard(directory=directory, html=True), name="dashboard")
