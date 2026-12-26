from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text

from .config import get_settings
from .db import get_engine
from .routers import admin, auth, imports, ledger

app = FastAPI(title="Financial Intelligence & Audit Platform", docs_url="/api/docs", openapi_url="/api/openapi.json")


@app.middleware("http")
async def guard(request: Request, call_next):
    # With the SameSite=Strict cookie, a custom header stops cross-site form posts
    if request.method not in ("GET", "HEAD", "OPTIONS") and request.headers.get("x-requested-with") != "fin":
        return JSONResponse({"detail": {"code": "bad_request", "params": {}}}, 400)
    response = await call_next(request)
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
    return {"status": "ok", "environment": get_settings().environment}


for r in (auth.router, admin.router, ledger.router, imports.router):
    app.include_router(r)
