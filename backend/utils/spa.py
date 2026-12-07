"""Serve the built React console from the API process (used when there is no nginx in front)."""
from pathlib import Path
from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

CSP = ("default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
       "connect-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'")


def mount_frontend(app: FastAPI, dist_dir: str) -> None:
    dist = Path(dist_dir).resolve()
    index = dist / "index.html"
    if not index.is_file():
        raise RuntimeError(f"FRONTEND_DIST={dist} has no index.html; run 'npm run build' in frontend/")

    # Registered last, so every /api route takes precedence
    @app.get("/{path:path}", include_in_schema=False)
    def spa(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        target = (dist / path).resolve()
        if path and target.is_file() and target.is_relative_to(dist):
            # Vite content-hashes everything under assets/, so it can be cached forever
            cache = "public, max-age=31536000, immutable" if path.startswith("assets/") else "no-cache"
            return FileResponse(target, headers={"Cache-Control": cache})
        # Client-side routes (/endpoints/12, /policies, ...) all load the app shell
        return FileResponse(index, headers={"Cache-Control": "no-cache", "Content-Security-Policy": CSP})
