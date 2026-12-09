import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from app.agent import v2
from app.config import settings
from app.logging_config import configure_logging
from app.routers import analytics, ask_v2, health, share
from app.services.analytics_service import analytics_service

# Vercel's filesystem is read-only, so the embedding models ship inside the deployment (see docs/VERCEL.md).
if os.getenv("VERCEL"):
    os.environ.setdefault("FASTEMBED_CACHE_PATH", str(Path(__file__).resolve().parent / "vercel_models"))

configure_logging()

if os.getenv("SENTRY_DSN"):
    import sentry_sdk
    from sentry_sdk.integrations.logging import LoggingIntegration

    # Questions are health data: no request bodies, no user data. Logs (INFO and up) go to Sentry too, so never log question text.
    sentry_sdk.init(dsn=os.environ["SENTRY_DSN"], max_request_body_size="never",
                    traces_sample_rate=float(os.getenv("SENTRY_TRACES_RATE", "0.1")), environment=os.getenv("VERCEL_ENV", "development"),
                    integrations=[LoggingIntegration()])
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("Starting Medical QA Server")
    # Wait for the v2 models and the DB before accepting traffic, so the first request is not a connection error.
    # The v1 engine (PubMedBERT, ~900MB) is no longer preloaded; v1 endpoints still initialise it on first use.
    await asyncio.gather(v2.warmup(), asyncio.to_thread(analytics_service.initialize_db))
    logger.info("All services ready; accepting requests")
    yield
    logger.info("Shutting down Medical QA Server")

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="MediQA v2: medical Q&A from NIH sources with streamed, cited answers, as an API and a React PWA.",
    lifespan=lifespan
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.CORS_ORIGINS,
    allow_credentials=False,
    allow_methods=["GET", "POST", "DELETE"],
    allow_headers=["Content-Type", "X-API-Key"],
)

# API Routers
app.include_router(health.router, prefix="/api/v2", tags=["Health"])
app.include_router(ask_v2.router, prefix="/api/v2", tags=["QA Agent v2"])
app.include_router(share.router, prefix="/api/v2", tags=["Sharing"])
app.include_router(analytics.router, prefix="/api/v1/analytics", tags=["Analytics & Cost Monitoring"])

# --- React PWA (built into frontend/dist) -----------------------------------
DIST_DIR = Path(__file__).resolve().parent / "frontend" / "dist"

if (DIST_DIR / "assets").is_dir():
    app.mount("/assets", StaticFiles(directory=DIST_DIR / "assets"), name="assets")

# Root-level PWA files the browser requests by fixed name.
PWA_FILES = {
    "/manifest.json": "application/manifest+json",
    "/sw.js": "application/javascript",
    "/icon-192.png": "image/png",
    "/icon-512.png": "image/png",
    "/favicon.svg": "image/svg+xml",
}


def _register_pwa_file(url_path: str, media_type: str) -> None:
    @app.get(url_path, include_in_schema=False)
    def serve_pwa_file():
        file = DIST_DIR / url_path.lstrip("/")
        if not file.is_file():
            raise HTTPException(status_code=404, detail="Not found")
        headers = {"Cache-Control": "no-cache"} if url_path == "/sw.js" else None
        return FileResponse(file, media_type=media_type, headers=headers)


for _path, _type in PWA_FILES.items():
    _register_pwa_file(_path, _type)


@app.get("/healthz", include_in_schema=False)
@app.get("/health", include_in_schema=False)  # the name Admin Hub's "Check the app now" looks for
def liveness():
    """Cheap liveness probe for container orchestrators and Admin Hub (no dependency checks)."""
    return {"status": "ok"}


@app.get("/s/{token}", include_in_schema=False)
def shared_page(token: str):
    """A shared conversation is the same single-page app; it reads the token from the URL and asks the API for the content."""
    index = DIST_DIR / "index.html"
    if not index.is_file():
        raise HTTPException(status_code=404, detail="Not found")
    # Not for search engines, and the link must not leak to other sites through the Referer header.
    return FileResponse(index, headers={"X-Robots-Tag": "noindex, nofollow", "Referrer-Policy": "no-referrer", "Cache-Control": "no-cache"})


@app.get("/", include_in_schema=False)
def read_root():
    index = DIST_DIR / "index.html"
    if index.is_file():
        return FileResponse(index)
    return {"status": "running", "message": "MediQA Bot API is live"}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=int(os.getenv("PORT", 8080)))  # noqa: S104
