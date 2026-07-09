"""
FastAPI application — 30% milestone.

Wires:
  - CORS  (frontend on localhost:5500)
  - Static file serving  (uploads and processed images)
  - Error handler registration
  - ImageProcessor dependency  (built once at startup, injected into the route)
  - Gemini (constructed only if GEMINI_API_KEY is present)

This file is pure composition/wiring — no business logic lives here.
"""

import logging
import logging.handlers
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from app.api.products import router as products_router
from app.api.upload import router as upload_router, get_image_processor
from app.config import get_settings
from app.core.error_handlers import register_error_handlers
from app.services.gemini_service import GeminiService
from app.services.image_processor import ImageProcessor
from app.services.image_validator import ImageValidator
from app.services.aruco_detector import ArucoDetector
from app.services.object_detector import ObjectDetector
from app.services.room_analyser import RoomAnalyser


def _configure_logging(settings) -> None:
    Path("logs").mkdir(exist_ok=True)
    root = logging.getLogger()
    if root.handlers:
        return
    root.setLevel(settings.LOG_LEVEL)
    fmt = logging.Formatter("%(asctime)s | %(levelname)-8s | %(name)s | %(message)s")
    sh = logging.StreamHandler()
    sh.setFormatter(fmt)
    root.addHandler(sh)
    fh = logging.handlers.RotatingFileHandler("logs/app.log", maxBytes=5_000_000, backupCount=3)
    fh.setFormatter(fmt)
    root.addHandler(fh)


def create_app() -> FastAPI:
    settings = get_settings()
    _configure_logging(settings)
    logger = logging.getLogger(__name__)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # ── Build the processing pipeline once at startup ──────────────
        gemini = None
        if settings.GEMINI_ENABLED and settings.GEMINI_API_KEY:
            try:
                gemini = GeminiService(
                    api_key=settings.GEMINI_API_KEY,
                    model=settings.GEMINI_MODEL,
                )
                logger.info("Gemini service initialised (model=%s)", settings.GEMINI_MODEL)
            except Exception as exc:
                logger.warning("Gemini init failed — running without it: %s", exc)
        else:
            logger.info("Gemini disabled or key not configured — skipping.")

        detector = ObjectDetector(model_name="yolov8n.pt")
        if not detector.is_available:
            logger.warning(
                "ultralytics not installed — YOLO object detection disabled. "
                "Run: pip install ultralytics"
            )

        processor = ImageProcessor(
            settings=settings,
            validator=ImageValidator(settings),
            room_analyser=RoomAnalyser(),
            aruco_detector=ArucoDetector(),
            object_detector=detector,
            gemini_service=gemini,
        )

        # Override the dependency so the route receives the real processor
        app.dependency_overrides[get_image_processor] = lambda: processor
        logger.info("%s ready", settings.APP_NAME)
        yield
        app.dependency_overrides.clear()

    app = FastAPI(
        title=settings.APP_NAME,
        version=settings.APP_VERSION,
        debug=settings.DEBUG,
        lifespan=lifespan,
    )

    # ── CORS ────────────────────────────────────────────────────────────
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # ── Error handlers ─────────────────────────────────────────────────
    register_error_handlers(app)

    # ── Routers ────────────────────────────────────────────────────────
    app.include_router(products_router)
    app.include_router(upload_router)

    # ── Static file serving for uploaded + processed images ─────────────
    Path(settings.UPLOAD_DIR).mkdir(parents=True, exist_ok=True)
    Path(settings.PROCESSED_DIR).mkdir(parents=True, exist_ok=True)
    app.mount("/uploads",   StaticFiles(directory=settings.UPLOAD_DIR),   name="uploads")
    app.mount("/processed", StaticFiles(directory=settings.PROCESSED_DIR), name="processed")

    # ── Health check ────────────────────────────────────────────────────
    @app.get("/", tags=["health"])
    def root():
        return {"status": "ok", "service": settings.APP_NAME, "version": settings.APP_VERSION}

    @app.get("/health", tags=["health"])
    def health():
        return {"status": "healthy"}

    return app


app = create_app()
