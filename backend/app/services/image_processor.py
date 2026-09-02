"""
Image Processing Pipeline — v6 (Hybrid: CV zones + YOLO objects + AI)
─────────────────────────────────────────────────────────────────────
Visual output layers (bottom → top):
  1. Floor      — semi-transparent green fill   (OpenCV RoomAnalyser)
  2. Walls      — semi-transparent blue fill    (OpenCV RoomAnalyser)
  3. Windows/Doors overlays                     (OpenCV RoomAnalyser)
  4. Placeable  — bright GREEN fill on open floor (RoomAnalyser)
  5. Blocked    — red fill near doors/windows   (RoomAnalyser)
  6. Objects    — colour-coded bounding boxes   (YOLOv8)

AI data (returned for frontend, not drawn on image):
  ScenePipeline: Step1(HF) → Step2(Groq) ║ Step3(Gemini)
"""

import logging
import uuid
from dataclasses import dataclass
from pathlib import Path

import cv2
import numpy as np
from PIL import Image

from app.config import Settings
from app.core.exceptions import ImageProcessingError, StorageError
from app.services.image_validator import ImageValidator
from app.services.aruco_detector import ArucoDetector, MarkerResult
from app.services.scene_pipeline import ScenePipeline
from app.services.object_detector import ObjectDetector
from app.services.room_analyser import RoomAnalyser, RegionBox

logger = logging.getLogger(__name__)

_FRONTEND_ROOT = Path(__file__).resolve().parents[3] / "frontend"

FONT = cv2.FONT_HERSHEY_SIMPLEX

# BGR colours for YOLO object labels
_OBJ_CLR = {
    "Person":       (  0, 100, 255),
    "Chair":        ( 50, 170, 255),
    "Sofa / Couch": ( 50, 170, 255),
    "Bed":          (255, 100,   0),
    "Dining Table": (255, 100,   0),
    "Laptop":       (  0,  80, 200),
    "Book":         (150, 150,   0),
    "TV / Monitor": (  0,  80, 200),
    "Potted Plant": ( 60, 200,  60),
    "Bottle":       (  0, 200, 200),
    "Cup":          (  0, 200, 200),
    "Cell Phone":   (  0,  80, 200),
    "Backpack":     (180,   0, 180),
}
_DEFAULT_CLR = (200, 120, 50)


@dataclass
class ProcessingResult:
    upload_id:       str
    filename:        str
    original_path:   str
    processed_path:  str
    markers:         MarkerResult
    scene_analysis:  dict
    file_size_bytes: int


class ImageProcessor:
    def __init__(
        self,
        settings:       Settings,
        validator:      ImageValidator,
        aruco_detector: ArucoDetector,
        scene_pipeline: ScenePipeline = None,
        recommendation_service = None,
        room_staging_service = None,
    ) -> None:
        self._settings       = settings
        self._validator      = validator
        self._aruco_detector = aruco_detector
        self._scene_pipeline = scene_pipeline
        self._recommendation_service = recommendation_service
        self._room_staging_service = room_staging_service
        self._object_detector = ObjectDetector(model_name="yolov8n-seg.pt")
        self._room_analyser   = RoomAnalyser()

        self._upload_dir    = Path(settings.UPLOAD_DIR)
        self._processed_dir = Path(settings.PROCESSED_DIR)
        self._upload_dir.mkdir(parents=True, exist_ok=True)
        self._processed_dir.mkdir(parents=True, exist_ok=True)

    # ── Main entry ────────────────────────────────────────────────────

    def process(self, *, filename: str, content_type: str, raw_bytes: bytes, category: str | None = None) -> ProcessingResult:
        # 1. Validate
        self._validator.validate(
            filename=filename, content_type=content_type, raw_bytes=raw_bytes,
        )

        # 2. Save original
        upload_id      = uuid.uuid4().hex
        ext            = Path(filename).suffix.lower() or ".jpg"
        original_name  = f"{upload_id}_original{ext}"
        processed_name = f"{upload_id}_processed{ext}"
        stage_name     = f"{upload_id}_stage{ext}"
        original_path  = self._upload_dir    / original_name
        processed_path = self._processed_dir / processed_name
        stage_path     = self._processed_dir / stage_name

        try:
            original_path.write_bytes(raw_bytes)
        except OSError as exc:
            raise StorageError("Failed to save uploaded file.", details={"reason": str(exc)})

        # 3. Decode + resize
        try:
            arr   = np.frombuffer(raw_bytes, np.uint8)
            image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if image is None:
                raise ImageProcessingError("OpenCV could not decode the image.")
            h, w = image.shape[:2]
            if w > 1280:
                scale = 1280 / w
                image = cv2.resize(image, (1280, int(h * scale)), interpolation=cv2.INTER_AREA)
        except ImageProcessingError:
            raise
        except Exception as exc:
            raise ImageProcessingError("Preprocessing failed.", details={"reason": str(exc)})

        clean_image = image.copy()

        # 4. ArUco markers
        marker_result = MarkerResult(found=False, count=0)
        try:
            image, marker_result = self._aruco_detector.detect(image)
        except Exception as exc:
            logger.warning("ArUco detection failed (continuing): %s", exc)

        # 5. YOLO object detection on CLEAN image
        yolo_objects = []
        object_boxes = []
        try:
            _, yolo_result = self._object_detector.detect(clean_image)
            yolo_objects = yolo_result.detected
            object_boxes = [
                RegionBox(x=o.x, y=o.y, w=o.w, h=o.h) for o in yolo_objects
            ]
            logger.info("YOLO: %d objects %s", len(yolo_objects), [o.label for o in yolo_objects])
        except Exception as exc:
            logger.warning("YOLO failed (continuing): %s", exc)

        # 6. RoomAnalyser — floor/walls/placeable(GREEN)/blocked overlays
        regions = None
        try:
            annotated, regions = self._room_analyser.analyse(clean_image, object_boxes)
        except Exception as exc:
            logger.warning("RoomAnalyser failed (continuing): %s", exc)
            annotated = clean_image.copy()

        # 7. Draw YOLO boxes on top
        annotated = _draw_yolo_boxes(annotated, yolo_objects)

        # 8. Save processed (CV-annotated) image
        try:
            cv2.imwrite(str(processed_path), annotated)
        except Exception as exc:
            raise StorageError("Failed to save processed image.", details={"reason": str(exc)})

        # 9. Save stage (clean) for AI pipeline
        try:
            cv2.imwrite(str(stage_path), clean_image)
        except Exception as exc:
            raise StorageError("Failed to save stage image.", details={"reason": str(exc)})

        # 10. AI Scene Pipeline (data for frontend — does NOT overwrite CV image)
        scene_analysis = {"step1": {}, "step2": {}, "step3": {}, "items": [], "timings": {}}
        if self._scene_pipeline is not None:
            try:
                ai_tmp = self._processed_dir / f"{upload_id}_ai_tmp{ext}"
                scene_analysis = self._scene_pipeline.analyze(
                    image_path=str(ai_tmp),
                    resized_image_path=str(stage_path),
                )
                ai_tmp.unlink(missing_ok=True)
            except Exception as exc:
                logger.warning("ScenePipeline failed (non-fatal): %s", exc)

        # 10b. Furniture recommendations — CLIP visual similarity vs. catalog
        recommendations: list[dict] = []
        room_pil = Image.fromarray(cv2.cvtColor(clean_image, cv2.COLOR_BGR2RGB))
        if self._recommendation_service is not None:
            try:
                recommendations = self._recommendation_service.recommend(room_pil, top_k=8, category=category)
            except Exception as exc:
                logger.warning("Recommendation lookup failed (non-fatal): %s", exc)

        # 10c. Stage top-3 recommendations directly into the room photo
        # (composited preview only — the user's own uploaded photo is never modified)
        if self._room_staging_service is not None and recommendations and regions and regions.placeable_spaces:
            zone_box = regions.placeable_spaces[0].to_dict()  # largest open floor area
            for idx, rec in enumerate(recommendations[:3]):
                try:
                    product_image_path = _FRONTEND_ROOT / rec["image_url"].lstrip("./")
                    staged = self._room_staging_service.stage_recommendation(
                        room_image=room_pil,
                        zone_box=zone_box,
                        product_id=rec["id"],
                        product_image_path=product_image_path,
                    )
                    staged_name = f"{upload_id}_staged_{idx}{ext}"
                    staged_path = self._processed_dir / staged_name
                    staged.save(staged_path)
                    rec["staged_image_url"] = f"/processed/{staged_name}"
                except Exception as exc:
                    logger.warning("Room staging failed for product %s (non-fatal): %s", rec.get("id"), exc)
                    rec["staged_image_url"] = None
        else:
            for rec in recommendations:
                rec.setdefault("staged_image_url", None)

        # 11. Enrich response with YOLO + zone data
        scene_analysis["yolo_objects"] = [o.to_dict() for o in yolo_objects]
        scene_analysis["recommendations"] = recommendations
        if regions:
            scene_analysis["zones"] = regions.summary()

        # 12. Cleanup
        try:
            stage_path.unlink(missing_ok=True)
        except Exception:
            pass

        logger.info(
            "Pipeline done — id=%s markers=%s yolo=%d ai_items=%d",
            upload_id, marker_result.ids,
            len(yolo_objects), len(scene_analysis.get("items", [])),
        )

        return ProcessingResult(
            upload_id=upload_id,
            filename=filename,
            original_path=f"/uploads/{original_name}",
            processed_path=f"/processed/{processed_name}",
            markers=marker_result,
            scene_analysis=scene_analysis,
            file_size_bytes=len(raw_bytes),
        )


# ── YOLO box drawing (on top of zone overlays) ────────────────────────

def _draw_yolo_boxes(image: np.ndarray, objects) -> np.ndarray:
    """Draw YOLO object outlines (real segmentation shape when available,
    falling back to a bounding box) with labels."""
    h, w = image.shape[:2]
    for obj in objects:
        colour = _OBJ_CLR.get(obj.label, _DEFAULT_CLR)
        polygon = getattr(obj, "polygon", None)

        if polygon and len(polygon) >= 3:
            pts = np.array(polygon, dtype=np.int32).reshape((-1, 1, 2))
            overlay = image.copy()
            cv2.fillPoly(overlay, [pts], colour)
            cv2.addWeighted(overlay, 0.25, image, 0.75, 0, image)
            cv2.polylines(image, [pts], True, colour, 2, cv2.LINE_AA)
            lx0, ly0 = int(pts[:, 0, 0].min()), int(pts[:, 0, 1].min())
        else:
            x1, y1 = obj.x, obj.y
            x2, y2 = obj.x + obj.w, obj.y + obj.h
            overlay = image.copy()
            cv2.rectangle(overlay, (x1, y1), (x2, y2), colour, -1)
            cv2.addWeighted(overlay, 0.15, image, 0.85, 0, image)
            cv2.rectangle(image, (x1, y1), (x2, y2), colour, 2, cv2.LINE_AA)
            lx0, ly0 = x1, y1

        # Label
        label = f"{obj.label} {int(obj.confidence * 100)}%"
        scale = max(w / 1800, 0.44)
        (tw, th), bl = cv2.getTextSize(label, FONT, scale, 2)
        lx = max(2, min(lx0, w - tw - 12))
        ly = ly0 - 6 if ly0 - th - 6 >= 0 else ly0 + th + 8
        ly = max(th + 6, min(ly, h - bl - 2))
        cv2.rectangle(image, (lx - 4, ly - th - 5), (lx + tw + 4, ly + bl + 2), (20, 20, 20), -1)
        cv2.rectangle(image, (lx - 4, ly - th - 5), (lx, ly + bl + 2), colour, -1)
        cv2.putText(image, label, (lx + 2, ly), FONT, scale, (255, 255, 255), 2, cv2.LINE_AA)

    return image
