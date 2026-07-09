"""
POST /api/upload
─────────────────
Full pipeline response including:
  - Room zone analysis (OpenCV)
  - Detected objects with labels (YOLOv8)
  - ArUco marker detection
  - Gemini room description (optional)
"""

import logging

from fastapi import APIRouter, Depends, File, UploadFile
from pydantic import BaseModel

from app.services.image_processor import ImageProcessor, ProcessingResult

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api", tags=["upload"])


# ── Response models ────────────────────────────────────────────────────────

class MarkerOut(BaseModel):
    found: bool
    count: int
    ids:   list[int]


class RegionBoxOut(BaseModel):
    x: int; y: int; w: int; h: int


class RegionsOut(BaseModel):
    floor_detected:        bool
    wall_count:            int
    window_count:          int
    door_count:            int
    placeable_space_count: int
    blocked_zone_count:    int
    floor:                 RegionBoxOut | None
    walls:                 list[RegionBoxOut]
    windows:               list[RegionBoxOut]
    doors:                 list[RegionBoxOut]
    placeable_spaces:      list[RegionBoxOut]
    blocked_zones:         list[RegionBoxOut]


class DetectedObjectOut(BaseModel):
    label:      str
    confidence: float
    x: int; y: int; w: int; h: int


class ObjectsOut(BaseModel):
    object_count:   int
    unique_objects: list[str]
    objects:        list[DetectedObjectOut]


class UploadResponse(BaseModel):
    upload_id:           str
    filename:            str
    original_image_url:  str
    processed_image_url: str
    markers:             MarkerOut
    regions:             RegionsOut
    objects:             ObjectsOut
    gemini_description:  str
    file_size_bytes:     int
    message:             str


# ── Dependency ────────────────────────────────────────────────────────────

def get_image_processor() -> ImageProcessor:
    raise NotImplementedError("ImageProcessor not wired — check main.py")


# ── Route ─────────────────────────────────────────────────────────────────

@router.post("/upload", response_model=UploadResponse,
             summary="Upload room image — full AI analysis pipeline")
async def upload_image(
    file: UploadFile = File(...),
    processor: ImageProcessor = Depends(get_image_processor),
) -> UploadResponse:

    raw_bytes = await file.read()
    result: ProcessingResult = processor.process(
        filename     = file.filename or "upload.jpg",
        content_type = file.content_type or "image/jpeg",
        raw_bytes    = raw_bytes,
    )

    # ── Marker message ─────────────────────────────────────────────
    if result.markers.found:
        marker_msg = (
            f"{result.markers.count} ArUco marker(s) found — "
            f"IDs: {result.markers.ids}"
        )
    else:
        marker_msg = "No ArUco markers detected."

    # ── Regions ────────────────────────────────────────────────────
    s = result.regions.summary()

    def _box(d):
        return RegionBoxOut(**d) if d else None

    regions_out = RegionsOut(
        floor_detected        = s["floor_detected"],
        wall_count            = s["wall_count"],
        window_count          = s["window_count"],
        door_count            = s["door_count"],
        placeable_space_count = s["placeable_space_count"],
        blocked_zone_count    = s["blocked_zone_count"],
        floor                 = _box(s["floor"]),
        walls                 = [RegionBoxOut(**b) for b in s["walls"]],
        windows               = [RegionBoxOut(**b) for b in s["windows"]],
        doors                 = [RegionBoxOut(**b) for b in s["doors"]],
        placeable_spaces      = [RegionBoxOut(**b) for b in s["placeable_spaces"]],
        blocked_zones         = [RegionBoxOut(**b) for b in s["blocked_zones"]],
    )

    # ── Detected objects ───────────────────────────────────────────
    obj_summary = result.objects.summary()
    objects_out = ObjectsOut(
        object_count   = obj_summary["object_count"],
        unique_objects = obj_summary["unique_objects"],
        objects        = [
            DetectedObjectOut(**o) for o in obj_summary["objects"]
        ],
    )

    return UploadResponse(
        upload_id           = result.upload_id,
        filename            = result.filename,
        original_image_url  = result.original_path,
        processed_image_url = result.processed_path,
        markers             = MarkerOut(
            found = result.markers.found,
            count = result.markers.count,
            ids   = result.markers.ids,
        ),
        regions             = regions_out,
        objects             = objects_out,
        gemini_description  = result.gemini_description,
        file_size_bytes     = result.file_size_bytes,
        message             = marker_msg,
    )
