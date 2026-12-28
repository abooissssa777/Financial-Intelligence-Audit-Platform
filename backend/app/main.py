from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import FileResponse, JSONResponse
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .config import get_settings
from .db import get_engine
from .routers import admin, analysis, auth, brand, calculations, desktop, imports, ledger, statements

app = FastAPI(title="Financial Intelligence & Audit Platform", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def guard(request: Request, call_next):
    # With the SameSite=Strict cookie, a custom header stops cross-site form posts
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "fin":
        return JSONResponse({"detail": {"code": "bad_request", "params": {}}}, 400)
    response = await call_next(request)
    if request.url.path.startswith("/api"):
        response.headers["Cache-Control"] = "no-store"
    return response


@app.exception_handler(RequestValidationError)
async def invalid(_: Request, e: RequestValidationError):
    fields = [".".join(str(p) for p in err["loc"][1:]) for err in e.errors()]
    return JSONResponse({"detail": {"code": "invalid_input", "params": {"fields": ", ".join(fields)}}}, 422)


@app.get("/api/health")
def health():
    with get_engine().connect() as c:
        c.execute(text("SELECT 1"))
    pdf = bool(getattr(getattr(app.state, "host", None), "pdf", None))
    return {"status": "ok", "environment": get_settings().environment, "desktop": get_settings().desktop, "pdf": pdf}


for r in (auth.router, admin.router, ledger.router, imports.router, statements.router, analysis.router, calculations.router, brand.router):
    app.include_router(r)

if get_settings().desktop:
    app.include_router(desktop.router)
    # A web page that points its own domain at 127.0.0.1 must not reach the program
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=["127.0.0.1", "localhost"])

if get_settings().static_dir:
    ROOT = Path(get_settings().static_dir).resolve()
    HEADERS = {  # the same policy nginx applies in the hosted setup
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "same-origin",
        "Content-Security-Policy": "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
        "font-src 'self' data:; frame-ancestors 'none'",
    }

    @app.get("/{path:path}", include_in_schema=False)
    def interface(path: str):
        if path.startswith("api/"):
            return JSONResponse({"detail": {"code": "not_found", "params": {}}}, 404)
        file = (ROOT / path).resolve()
        found = path and file.is_relative_to(ROOT) and file.is_file()
        # Windows can hold a wrong type for .js in its registry, and a module script then refuses to run
        kind = {".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml"}.get(file.suffix) if found else "text/html"
        cache = "public, max-age=31536000, immutable" if found and path.startswith("assets/") else "no-cache"
        return FileResponse(file if found else ROOT / "index.html", media_type=kind, headers=HEADERS | {"Cache-Control": cache})
