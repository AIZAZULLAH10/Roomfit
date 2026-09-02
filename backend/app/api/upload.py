"""
POST /api/upload
─────────────────
Full pipeline response including:
  - ArUco marker detection
  - Sequential Scene Pipeline: Step1(HuggingFace entity detection) ->
    Step2(Groq spatial zone reasoning) -> Step3(Gemini review/refine),
    plus the final merged items list used for the overlay render.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, File, Form, UploadFile
from pydantic import BaseModel

from app.services.image_processor import ImageProcessor, ProcessingResult

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["upload"])


# ── Response models ────────────────────────────────────────────────────────

class MarkerOut(BaseModel):
    found: bool
    count: int
    ids:   list[int]


class SceneItemOut(BaseModel):
    type:      str
    box:       list[int]
    label:     str
    color_hex: str | None = None


class RecommendationOut(BaseModel):
    id:          int
    name:        str
    category:    str
    subcategory: str
    price:       float
    image_url:   str
    similarity:  float
    staged_image_url: str | None = None


class SceneAnalysisOut(BaseModel):
    step1:   dict[str, Any]   # HuggingFace — detected entities (walls/doors/windows/objects/furniture/humans)
    step2:   dict[str, Any]   # Groq — blocked_zones / placeable_zones
    step3:   dict[str, Any]   # Gemini — reviewed/refined output
    items:   list[SceneItemOut]  # final merged items list (drawn on processed image)
    timings: dict[str, float]
    recommendations: list[RecommendationOut] = []


class UploadResponse(BaseModel):
    upload_id:           str
    filename:            str
    original_image_url:  str
    processed_image_url: str
    markers:              MarkerOut
    scene_analysis:        SceneAnalysisOut
    file_size_bytes:      int
    message:              str


# ── Dependency ────────────────────────────────────────────────────────────

def get_image_processor() -> ImageProcessor:
    raise NotImplementedError("ImageProcessor not wired — check main.py")


# ── Route ─────────────────────────────────────────────────────────────────

@router.post("/upload", response_model=UploadResponse,
             summary="Upload room image — full AI analysis pipeline")
async def upload_image(
    file: UploadFile = File(...),
    category: str | None = Form(default=None, description="Furniture category the user wants recommendations for"),
    processor: ImageProcessor = Depends(get_image_processor),
) -> UploadResponse:

    raw_bytes = await file.read()
    result: ProcessingResult = processor.process(
        filename     = file.filename or "upload.jpg",
        content_type = file.content_type or "image/jpeg",
        raw_bytes    = raw_bytes,
        category     = category,
    )

    # ── Marker message ─────────────────────────────────────────────
    if result.markers.found:
        marker_msg = (
            f"{result.markers.count} ArUco marker(s) found — "
            f"IDs: {result.markers.ids}"
        )
    else:
        marker_msg = "No ArUco markers detected."

    # ── Scene analysis (sequential HF -> Groq -> Gemini pipeline) ────────
    sa = result.scene_analysis or {}
    scene_out = SceneAnalysisOut(
        step1   = sa.get("step1", {}) or {},
        step2   = sa.get("step2", {}) or {},
        step3   = sa.get("step3", {}) or {},
        items   = [
            SceneItemOut(
                type      = str(it.get("type", "")),
                box       = [int(v) for v in it.get("box", [0, 0, 0, 0])],
                label     = str(it.get("label", "")),
                color_hex = it.get("color_hex"),
            )
            for it in sa.get("items", []) or []
            if isinstance(it, dict) and it.get("box")
        ],
        timings = sa.get("timings", {}) or {},
        recommendations = [
            RecommendationOut(**rec) for rec in sa.get("recommendations", []) or []
        ],
    )

    return UploadResponse(
        upload_id           = result.upload_id,
        filename             = result.filename,
        original_image_url   = result.original_path,
        processed_image_url  = result.processed_path,
        markers              = MarkerOut(
            found = result.markers.found,
            count = result.markers.count,
            ids   = result.markers.ids,
        ),
        scene_analysis        = scene_out,
        file_size_bytes       = result.file_size_bytes,
        message               = marker_msg,
    )
