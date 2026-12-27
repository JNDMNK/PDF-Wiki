"""Aufbau der Web-Anwendung."""

import sqlite3
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse

from . import backups, db, project
from . import search as search_index
from .config import Settings
from .routes import account, admin, articles, auth, documents, notes, search, system
from .security import RateLimiter
from .web import require_user
from .worker import Worker

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data: blob:; object-src 'none'; "
        # PDF.js braucht WebAssembly (für manche Scans) und eingebettete Schriften.
        "script-src 'self' 'wasm-unsafe-eval'; font-src 'self' data:; "
        "base-uri 'self'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "no-referrer",
}


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        backups.apply_pending(settings)
        db.migrate(settings.database_path, settings.backup_dir)
        search_index.index_all_documents(settings.database_path)
        auth.prepare_setup(settings)
        app.state.worker.start()
        scheduler = backups.Scheduler(settings)
        scheduler.start()
        try:
            yield
        finally:
            scheduler.stop()
            app.state.worker.stop()

    # Keine öffentliche API-Dokumentation: sie würde ohne Anmeldung Inhalte zeigen.
    app = FastAPI(
        lifespan=lifespan,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        # Normale Anfragen sind klein. Nur das Hochladen erlaubt mehr.
        max_body_size=1_000_000,
    )
    app.state.settings = settings
    app.state.worker = Worker(settings)
    app.state.limiter = RateLimiter()

    @app.middleware("http")
    async def csrf_protection(request: Request, call_next):
        """Ändernde Anfragen nur von der eigenen Oberfläche unter der richtigen Adresse."""
        if request.method not in ("GET", "HEAD", "OPTIONS"):
            origin = request.headers.get("origin")
            if origin is not None and origin != settings.origin:
                return JSONResponse(
                    {"detail": f"Bitte öffne die App unter {settings.app_url}"}, status_code=403
                )
            # Fremde Seiten können diesen Kopf nicht setzen (kein CORS erlaubt).
            if request.headers.get("x-requested-with") != "pdf-wiki":
                return JSONResponse({"detail": "Anfrage abgelehnt."}, status_code=403)
        return await call_next(request)

    @app.exception_handler(RequestValidationError)
    async def invalid_input(_: Request, error: RequestValidationError):
        fields = {str(problem["loc"][-1]) for problem in error.errors()}
        hints = {
            "username": "Benutzername: 3 bis 32 Zeichen, nur Buchstaben, Ziffern, . _ -",
            "password": "Das Passwort muss mindestens 10 Zeichen lang sein.",
            "new_password": "Das neue Passwort muss mindestens 10 Zeichen lang sein.",
        }
        message = " ".join(hints[f] for f in sorted(fields) if f in hints)
        return JSONResponse({"detail": message or "Die Eingabe ist ungültig."}, status_code=422)

    for router in (
        auth.router,
        account.router,
        admin.router,
        documents.router,
        search.router,
        notes.router,
        articles.router,
        system.router,
    ):
        app.include_router(router)

    @app.middleware("http")
    async def security_headers(request: Request, call_next):
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        if request.url.path.startswith("/api/"):
            response.headers["Cache-Control"] = "no-store"
        return response

    @app.get("/api/health")
    def health():
        try:
            with db.connect(settings.database_path) as connection:
                db.schema_version(connection)
        except sqlite3.Error:
            return JSONResponse({"status": "error"}, status_code=503)
        return {"status": "ok"}

    @app.get("/api/app", dependencies=[Depends(require_user)])
    def app_details():
        return {**project.app_info(), "version": project.version()}

    @app.get("/api/changelog", dependencies=[Depends(require_user)])
    def changelog():
        return {"markdown": project.changelog()}

    # Für "Zum Startbildschirm hinzufügen". Enthält nichts Vertrauliches, darum ohne Anmeldung.
    @app.get("/manifest.webmanifest", include_in_schema=False)
    def manifest():
        title = project.app_info()["title"]
        icon = [
            {
                "src": f"/icon-{size}.png",
                "sizes": f"{size}x{size}",
                "type": "image/png",
                "purpose": "any maskable",
            }
            for size in (192, 512)
        ]
        return JSONResponse(
            {
                "name": title,
                "short_name": title,
                "lang": "de",
                "start_url": "/",
                "display": "standalone",
                "background_color": "#15171a",
                "theme_color": "#15171a",
                "icons": icon,
            },
            media_type="application/manifest+json",
        )

    static_root = settings.static_dir.resolve()

    @app.get("/{path:path}", include_in_schema=False)
    def frontend(path: str):
        if path == "api" or path.startswith("api/"):
            raise HTTPException(404, "Diese Adresse gibt es nicht.")
        candidate = (static_root / path).resolve()
        if candidate.is_relative_to(static_root) and candidate.is_file():
            return FileResponse(candidate)
        index = static_root / "index.html"
        if not index.is_file():
            raise HTTPException(404, "Die Oberfläche ist nicht gebaut.")
        return FileResponse(index, headers={"Cache-Control": "no-cache"})

    return app
