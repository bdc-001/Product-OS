import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.gzip import GZipMiddleware

from app import models as _models  # noqa: F401
from app.api.routers import public_router, router
from app.bootstrap import bootstrap
from app.clients.llm import AiNotConfigured
from app.config import settings, validate_startup

log = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    from app.logging_setup import configure_logging

    configure_logging()  # pipelines run inside this process (inline worker); show their errors in the console
    validate_startup()
    bootstrap()
    from app.pipelines import scheduler, worker

    if (settings.env_value("run_worker") or "").strip().lower() == "inline":
        worker.start()
    if settings.env_value("run_scheduler"):
        scheduler.start()
    try:
        yield
    finally:
        scheduler.stop()
        worker.stop()


_docs = not settings.is_production
app = FastAPI(
    title=settings.app_name,
    lifespan=lifespan,
    docs_url="/docs" if _docs else None,
    redoc_url=None,
    openapi_url="/openapi.json" if _docs else None,
)
app.add_middleware(GZipMiddleware, minimum_size=500)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AiNotConfigured)
def ai_not_configured(_request, exc: AiNotConfigured):
    """An AI feature in a workspace without usable AI models: a clear 409 the UI shows as a setup prompt."""
    return JSONResponse(status_code=409, content={"detail": str(exc), "code": "ai_not_configured"})


app.include_router(public_router, prefix="/api")
app.include_router(router, prefix="/api")


@app.get("/")
def root():
    return {"name": settings.app_name}
