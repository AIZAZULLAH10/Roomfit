"""
Image Processing Pipeline — v3
────────────────────────────────
Sequence:
  1. Validate    — ImageValidator
  2. Save        — storage/uploads/
  3. Preprocess  — OpenCV resize, denoise, brighten
  4. Room zones  — RoomAnalyser: floor, wall, window, placeable, blocked
  5. Objects     — ObjectDetector (YOLOv8): person, bed, chair, shoe, etc.
                   Skipped gracefully if ultralytics not installed.
  6. ArUco       — ArucoDetector: detect printed markers
  7. Save        — storage/processed/
  8. Gemini      — optional room description
"""

import logging
import uuid
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np

from app.config import Settings
from app.core.exceptions import ImageProcessingError, StorageError
from app.services.image_validator import ImageValidator
from app.services.aruco_detector import ArucoDetector, MarkerResult
from app.services.room_analyser import RoomAnalyser, RoomRegions
from app.services.object_detector import ObjectDetector, ObjectDetectionResult

logger = logging.getLogger(__name__)


@dataclass
class ProcessingResult:
    upload_id:          str
    filename:           str
    original_path:      str
    processed_path:     str
    markers:            MarkerResult
    regions:            RoomRegions
    objects:            ObjectDetectionResult
    gemini_description: str
    file_size_bytes:    int


class ImageProcessor:
    def __init__(
        self,
        settings:        Settings,
        validator:       ImageValidator,
        room_analyser:   RoomAnalyser,
        aruco_detector:  ArucoDetector,
        object_detector: ObjectDetector,
        gemini_service=None,
    ) -> None:
        self._settings        = settings
        self._validator       = validator
        self._room_analyser   = room_analyser
        self._aruco_detector  = aruco_detector
        self._object_detector = object_detector
        self._gemini          = gemini_service

        self._upload_dir    = Path(settings.UPLOAD_DIR)
        self._processed_dir = Path(settings.PROCESSED_DIR)
        self._upload_dir.mkdir(parents=True, exist_ok=True)
        self._processed_dir.mkdir(parents=True, exist_ok=True)

    def process(self, *, filename: str, content_type: str, raw_bytes: bytes) -> ProcessingResult:
        # ── 1. Validate ───────────────────────────────────────────────
        self._validator.validate(
            filename=filename, content_type=content_type, raw_bytes=raw_bytes
        )

        # ── 2. Save original ──────────────────────────────────────────
        upload_id      = uuid.uuid4().hex
        ext            = Path(filename).suffix.lower() or ".jpg"
        original_name  = f"{upload_id}_original{ext}"
        processed_name = f"{upload_id}_processed{ext}"
        original_path  = self._upload_dir    / original_name
        processed_path = self._processed_dir / processed_name

        try:
            original_path.write_bytes(raw_bytes)
        except OSError as exc:
            raise StorageError("Failed to save uploaded file.", details={"reason": str(exc)})

        # ── 3. Decode + resize (keep clean copy for YOLO) ────────────
        try:
            arr   = np.frombuffer(raw_bytes, np.uint8)
            image = cv2.imdecode(arr, cv2.IMREAD_COLOR)
            if image is None:
                raise ImageProcessingError("OpenCV could not decode the image.")
            # Resize only — no blur/contrast yet
            h, w = image.shape[:2]
            if w > 1280:
                scale = 1280 / w
                image = cv2.resize(image, (1280, int(h * scale)), interpolation=cv2.INTER_AREA)
            clean_image = image.copy()  # clean copy for YOLO (no blur)
            image = self._preprocess(image)  # blur + contrast for room analysis
        except ImageProcessingError:
            raise
        except Exception as exc:
            raise ImageProcessingError("Preprocessing failed.", details={"reason": str(exc)})

        # ── 4. Room zone analysis (OpenCV) — on preprocessed image ───
        regions = RoomRegions()
        try:
            image, regions = self._room_analyser.analyse(image)
        except Exception as exc:
            logger.warning("Room analysis failed (continuing): %s", exc)

        # ── 5. Object detection (YOLO) — on CLEAN image for accuracy ─
        obj_result = ObjectDetectionResult()
        try:
            _, obj_result = self._object_detector.detect(clean_image)
            # Re-draw YOLO boxes on the room-analysed image
            image = self._draw_yolo_on_image(image, obj_result)
        except Exception as exc:
            logger.warning("Object detection failed (continuing): %s", exc)

        # ── 6. ArUco marker detection ─────────────────────────────────
        marker_result = MarkerResult(found=False, count=0)
        try:
            image, marker_result = self._aruco_detector.detect(image)
        except Exception as exc:
            logger.warning("ArUco detection failed (continuing): %s", exc)

        # ── 7. Save processed image ───────────────────────────────────
        try:
            cv2.imwrite(str(processed_path), image)
        except Exception as exc:
            raise StorageError("Failed to save processed image.", details={"reason": str(exc)})

        # ── 8. Gemini description (optional) ─────────────────────────
        gemini_description = ""
        if self._gemini is not None:
            try:
                gemini_description = self._gemini.describe(str(original_path))
            except Exception as exc:
                logger.warning("Gemini failed (non-fatal): %s", exc)

        logger.info(
            "Pipeline done — upload_id=%s markers=%s objects=%d windows=%d placeable=%d",
            upload_id,
            marker_result.ids,
            len(obj_result.detected),
            len(regions.windows),
            len(regions.placeable_spaces),
        )

        return ProcessingResult(
            upload_id          = upload_id,
            filename           = filename,
            original_path      = f"/uploads/{original_name}",
            processed_path     = f"/processed/{processed_name}",
            markers            = marker_result,
            regions            = regions,
            objects            = obj_result,
            gemini_description = gemini_description,
            file_size_bytes    = len(raw_bytes),
        )

    def _preprocess(self, image: np.ndarray) -> np.ndarray:
        """Apply blur + contrast for room zone analysis. Resize is done before this."""
        image = cv2.GaussianBlur(image, (3, 3), 0)
        image = cv2.convertScaleAbs(image, alpha=1.15, beta=10)
        return image

    def _draw_yolo_on_image(self, image: np.ndarray, obj_result: ObjectDetectionResult) -> np.ndarray:
        """Re-draw YOLO bounding boxes + labels on the room-analysed image."""
        import cv2 as _cv2
        from app.services.object_detector import ROOM_CLASSES, FONT, LABEL_THICKNESS, BOX_THICKNESS

        h, w = image.shape[:2]
        for obj in obj_result.detected:
            x1, y1 = obj.x, obj.y
            x2, y2 = obj.x + obj.w, obj.y + obj.h
            # Find colour from ROOM_CLASSES by label
            colour = (200, 200, 200)  # default grey
            for cls_id, (lbl, col) in ROOM_CLASSES.items():
                if lbl == obj.label:
                    colour = col
                    break
            _cv2.rectangle(image, (x1, y1), (x2, y2), colour, BOX_THICKNESS, _cv2.LINE_AA)
            display = f"{obj.label} {int(obj.confidence * 100)}%"
            scale = max(w / 1800, 0.44)
            (tw, th), baseline = _cv2.getTextSize(display, FONT, scale, LABEL_THICKNESS)
            lx = max(2, min(x1, w - tw - 12))
            ly = y1 - 6
            if ly - th - 6 < 0:
                ly = y1 + th + 8
            ly = max(th + 6, min(ly, h - baseline - 2))
            _cv2.rectangle(image, (lx - 4, ly - th - 5), (lx + tw + 4, ly + baseline + 2), (20, 20, 20), -1)
            _cv2.rectangle(image, (lx - 4, ly - th - 5), (lx, ly + baseline + 2), colour, -1)
            _cv2.putText(image, display, (lx + 2, ly), FONT, scale, (255, 255, 255), LABEL_THICKNESS, _cv2.LINE_AA)
        return image
