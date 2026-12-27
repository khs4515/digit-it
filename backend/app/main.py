"""FastAPI application entrypoint for ScholarPulse API (v1)."""
import asyncio
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from app.config import settings
from app.database import Base, SessionLocal, engine
from app.logging_config import logger, purge_old_logs
from app.routers import admin_router, analytics_router, assessment_router, attempt_router, auth_router, course_router
from app.security import rate_limiter
from app.seed import normalize_instructor_names, seed_database

FRONTEND_DIST = Path(__file__).resolve().parents[2] / "frontend" / "dist"

# Per-IP sliding window limits for sensitive write endpoints.
RATE_LIMIT_RULES = {
    "/api/v1/auth/login": ("auth", 60),
    "/api/v1/auth/register": ("auth", 60),
    "/api/v1/assessments/ai-generate": ("ai", 60),
}


async def _daily_log_purge():
    while True:
        await asyncio.sleep(86400)
        try:
            purge_old_logs(retention_days=settings.LOG_RETENTION_DAYS)
            logger.info("Scheduled log purge completed (retention_days=%s)", settings.LOG_RETENTION_DAYS)
        except Exception:
            logger.exception("Scheduled log purge failed")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    # Ensure schema tables exist on startup (MySQL or SQLite dev preview)
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if settings.AUTO_SEED:
            seeded = seed_database(db)
            if seeded:
                logger.info("Seeded demonstration data for an empty database")
        changed = normalize_instructor_names(db)
        if changed:
            logger.info("Normalized %s instructor name(s)", changed)
    except Exception:
        logger.exception("Database seeding failed")
        raise
    finally:
        db.close()
    if settings.uses_ephemeral_sqlite:
        logger.warning(
            "Production is using a SQLite file inside the container. "
            "Data is lost on every redeploy, restart, and idle spin-down. "
            "Set DATABASE_URL to a managed MySQL database (with DB_SSL=true) "
            "or mount a persistent disk for the SQLite file."
        )
    logger.info(
        "ScholarPulse API started app=%s api_version=%s database=%s",
        settings.APP_NAME,
        settings.API_VERSION,
        "mysql" if settings.is_mysql else "sqlite",
    )
    purge_task = asyncio.create_task(_daily_log_purge())
    try:
        yield
    finally:
        purge_task.cancel()
        logger.info("ScholarPulse API stopped")


app = FastAPI(
    title="ScholarPulse API",
    description="REST API for ScholarPulse.",
    version=settings.API_VERSION,
    lifespan=lifespan,
)


def _security_headers(path: str) -> dict:
    headers = {
        "X-Content-Type-Options": "nosniff",
        "X-Frame-Options": "DENY",
        "Referrer-Policy": "strict-origin-when-cross-origin",
        "Permissions-Policy": "geolocation=(), microphone=(), camera=()",
    }
    if path.startswith("/api/"):
        headers["Cache-Control"] = "no-store"
    return headers


@app.middleware("http")
async def request_guard(request: Request, call_next):
    """Rate limiting, security headers, and structured request logging."""
    started = time.perf_counter()
    path = request.url.path
    client_ip = request.client.host if request.client else "unknown"

    rule = RATE_LIMIT_RULES.get(path)
    if rule and request.method == "POST":
        scope, window = rule
        max_requests = (
            settings.AUTH_RATE_LIMIT_PER_MIN if scope == "auth" else settings.AI_RATE_LIMIT_PER_MIN
        )
        try:
            rate_limiter.check(f"{scope}:{client_ip}", max_requests, window)
        except HTTPException as exc:
            logger.warning("Rate limit exceeded scope=%s path=%s client=%s", scope, path, client_ip)
            headers = _security_headers(path)
            headers.update(exc.headers or {})
            return JSONResponse(status_code=exc.status_code, content={"detail": exc.detail}, headers=headers)

    try:
        response = await call_next(request)
    except Exception:
        logger.exception("Unhandled error method=%s path=%s client=%s", request.method, path, client_ip)
        return JSONResponse(
            status_code=500,
            content={"detail": "Internal server error. Please try again later."},
            headers=_security_headers(path),
        )

    for key, value in _security_headers(path).items():
        response.headers.setdefault(key, value)

    if path.startswith("/api/"):
        duration_ms = (time.perf_counter() - started) * 1000.0
        status_code = response.status_code
        message = "request method=%s path=%s status=%s duration_ms=%.1f client=%s"
        args = (request.method, path, status_code, duration_ms, client_ip)
        if status_code >= 500:
            logger.error(message, *args)
        elif status_code >= 400:
            logger.warning(message, *args)
        else:
            logger.info(message, *args)
    return response


# CORS is added last so it wraps all other middleware and error responses.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    logger.warning("Request validation failed path=%s errors=%s", request.url.path, len(exc.errors()))
    errors = [
        {
            "loc": list(err.get("loc", [])),
            "msg": str(err.get("msg", "Invalid value")),
            "type": str(err.get("type", "value_error")),
        }
        for err in exc.errors()
    ]
    return JSONResponse(status_code=422, content={"detail": errors})


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception path=%s", request.url.path)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error. Please try again later."},
    )


app.include_router(auth_router.router)
app.include_router(admin_router.router)
app.include_router(course_router.router)
app.include_router(assessment_router.router)
app.include_router(attempt_router.router)
app.include_router(analytics_router.router)


@app.get("/api/v1/health", tags=["Health"])
def health_check():
    return {
        "status": "ok",
        "app": settings.APP_NAME,
        "api_version": settings.API_VERSION,
        "database_dialect": "mysql" if settings.is_mysql else "sqlite",
        "data_persistence": (
            "managed-mysql"
            if settings.is_mysql
            else ("container-file-check-disk" if settings.is_production else "local-file")
        ),
        "ai_provider": f"Gemini AI ({settings.GEMINI_MODEL})" if settings.GEMINI_API_KEY else "Built-in NLP Engine (Zero-Key Mode)",
    }


# Serve the production React build from the same process when it exists.
# This makes single-service local/hosted deployments simple; Vite dev still proxies /api separately.
if (FRONTEND_DIST / "index.html").is_file():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.is_dir():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
            raise HTTPException(status_code=404, detail="Not found")
        target = (FRONTEND_DIST / full_path).resolve()
        if full_path and FRONTEND_DIST.resolve() in target.parents and target.is_file():
            return FileResponse(target)
        return FileResponse(FRONTEND_DIST / "index.html")
