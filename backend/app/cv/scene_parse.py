"""
Semantic scene parsing — which pixels are floor, and which are things on it.

Everything about placement depends on knowing what floor is free, and every
attempt to infer that from the photo's appearance failed on real rooms:

  * Brightness. The previous occupancy mask called a pixel occupied when it
    was darker than the 85th percentile of luminance. In a room with pale
    walls and a dark wood floor that marks the floor itself as furniture — it
    claimed 89% of one frame, leaving 14 of 1056 candidate cells.

  * Edge density. Bare floor is supposed to be the smooth part of a room.
    Measured on a real photo, wood grain scored 0.32 against the coffee
    table's 0.26, so the floor was the busiest thing in the room.

  * Monocular depth. Deviation from the floor's depth trend put bare floor at
    6.75 sigma and a sofa at 5.11, so no threshold separates them.

  * COCO detection. YOLO's vocabulary has couch, chair and dining table and
    nothing else indoors. In a living room it found 13 objects and missed the
    coffee table, the ottomans and the rug — which were precisely the three
    things standing on the floor, so all of them counted as free space.

The common failure is inferring semantics from statistics. ADE20K is labelled
for exactly this question: of its 150 classes, `floor`, `rug`, `coffee table`,
`ottoman`, `sofa`, `armchair`, `cushion` and `stool` all exist, so the model
answers directly instead of being asked to guess from brightness or texture.
On the photo that defeated every heuristic above, it labels the coffee table
`coffee table` and the ottomans `coffee table` — not floor.

SegFormer-B0 is the smallest variant and runs in about 1.6s on CPU, which is
small against a pipeline that already takes twenty seconds.

Everything here is non-fatal. No model means None, and the caller keeps the
classical masks it used before.
"""

from __future__ import annotations

import logging
import threading
from typing import Any, Final

import cv2
import numpy as np

logger = logging.getLogger(__name__)

_MODEL_NAME: Final[str] = "nvidia/segformer-b0-finetuned-ade-512-512"

#: Surfaces furniture may stand on. A rug counts: it is floor you can put a
#: chair on, and excluding it would forbid the middle of most living rooms.
STANDABLE_LABELS: Final[frozenset[str]] = frozenset({
    "floor", "rug", "earth", "land",
})

#: Surfaces that are not floor but are not obstacles either — they are simply
#: elsewhere, and must not be mistaken for something standing in the way.
NON_FLOOR_BACKGROUND: Final[frozenset[str]] = frozenset({
    "wall", "ceiling", "sky", "windowpane", "painting", "door",
})

#: Things that stand on the floor and take up room on it. Used to find where
#: furniture meets the floor, so the floor under it can be counted as occupied.
FURNITURE_LABELS: Final[frozenset[str]] = frozenset({
    "bed", "cabinet", "sofa", "chair", "table", "armchair", "wardrobe", "desk",
    "bookcase", "chest of drawers", "coffee table", "ottoman", "stool", "bench",
    "counter", "kitchen island", "pool table", "fireplace", "buffet", "pedestal",
    "swivel chair", "shelf", "television receiver", "cradle", "crib",
})

#: Surfaces that make up a wall from floor to ceiling. Windows, doors and
#: pictures sit *in* the wall, so a column through them still measures the
#: wall's full height; furniture in front of it does not, and ends the span.
WALL_LIKE_LABELS: Final[frozenset[str]] = frozenset({
    "wall", "windowpane", "door", "doorframe", "screen door", "painting",
    "curtain", "blind", "mirror", "column", "radiator",
})

#: A column only counts as a wall span when at least this share of the pixels
#: between ceiling and floor are wall. Below it, something stands in front.
MIN_WALL_SHARE: Final[float] = 0.85

#: Spans shorter than this many pixels are too short to measure reliably.
MIN_SPAN_PX: Final[int] = 20

#: Image columns are sampled this far apart; neighbours add nothing new.
SPAN_COLUMN_STEP_PX: Final[int] = 4

#: Parsing runs with the photo's longer side at this many pixels, keeping its
#: proportions. ADE20K models are trained near 512px, so larger costs time
#: without adding accuracy; the map is upsampled to the photo afterwards.
INFERENCE_LONG_SIDE: Final[int] = 640

#: SegFormer downsamples by 32, so input sides are rounded to a multiple of it.
_INFERENCE_STRIDE: Final[int] = 32


def _inference_size(height: int, width: int) -> dict[str, int]:
    """Model input size that keeps the photo's aspect ratio.

    The processor's default squashes every photo into 512x512. A portrait
    phone shot is then half as wide as it should be, and thin floor detail —
    a rug in front of the bed — is squeezed below what the model can see.
    Small photos are scaled *up* to the same long side for the same reason.
    """
    scale = INFERENCE_LONG_SIDE / float(max(height, width))

    def snap(v: float) -> int:
        return max(_INFERENCE_STRIDE, int(round(v / _INFERENCE_STRIDE)) * _INFERENCE_STRIDE)

    return {"height": snap(height * scale), "width": snap(width * scale)}

#: Specks this small are boundary noise between two real regions.
MIN_REGION_FRACTION: Final[float] = 0.0005


class SceneParser:
    """Lazily loaded SegFormer wrapper. Safe to construct when unused."""

    def __init__(self) -> None:
        self._model: Any = None
        self._processor: Any = None
        self._id2label: dict[int, str] = {}
        self._failed = False
        self._lock = threading.Lock()

    def _ensure_loaded(self) -> bool:
        if self._model is not None:
            return True
        if self._failed:
            return False
        with self._lock:
            if self._model is not None:
                return True
            if self._failed:
                return False
            try:
                from transformers import (
                    SegformerForSemanticSegmentation,
                    SegformerImageProcessor,
                )

                self._processor = SegformerImageProcessor.from_pretrained(_MODEL_NAME)
                model = SegformerForSemanticSegmentation.from_pretrained(_MODEL_NAME)
                model.eval()
                self._model = model
                self._id2label = {
                    int(k): str(v) for k, v in model.config.id2label.items()
                }
                logger.info("ADE20K scene parser loaded (%s).", _MODEL_NAME)
                return True
            except Exception as exc:
                logger.warning("Scene parser unavailable (non-fatal): %s", exc)
                self._failed = True
                return False

    @property
    def id2label(self) -> dict[int, str]:
        return self._id2label

    def parse(self, image_bgr: np.ndarray) -> np.ndarray | None:
        """Per-pixel ADE20K class ids at the photo's own resolution."""
        return self.parse_scored(image_bgr)[0]

    def parse_scored(
        self, image_bgr: np.ndarray,
    ) -> tuple[np.ndarray | None, np.ndarray | None]:
        """Class ids plus the model's probability for each pixel's class.

        The probability is taken at the model's own (quarter-size) output and
        upsampled, so it costs a softmax over a small map rather than over the
        full frame. Both are None when the model is unavailable.
        """
        if image_bgr is None or image_bgr.ndim != 3:
            return None, None
        if not self._ensure_loaded():
            return None, None
        try:
            import torch

            height, width = image_bgr.shape[:2]
            rgb = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2RGB)
            inputs = self._processor(
                images=rgb, return_tensors="pt", size=_inference_size(height, width),
            )
            with torch.no_grad():
                logits = self._model(**inputs).logits
                top_prob = torch.softmax(logits, dim=1).max(dim=1).values[0]
                upsampled = torch.nn.functional.interpolate(
                    logits, size=(height, width), mode="bilinear", align_corners=False,
                )
            labels = upsampled.argmax(1)[0].cpu().numpy().astype(np.int32)
            confidence = cv2.resize(
                top_prob.cpu().numpy().astype(np.float32), (width, height),
                interpolation=cv2.INTER_LINEAR,
            )
            return labels, confidence
        except Exception as exc:
            logger.warning("Scene parsing failed (non-fatal): %s", exc)
            return None, None

    def _ids_for(self, names: frozenset[str]) -> list[int]:
        """Class ids whose label matches any of `names`.

        ADE20K labels are comma-separated synonym lists ("rug, carpet,
        carpeting"), so only the first name is compared.
        """
        return [
            i for i, label in self._id2label.items()
            if label.split(",")[0].strip().lower() in names
        ]

    def standable_mask(self, segmentation: np.ndarray) -> np.ndarray | None:
        """Floor a piece of furniture could stand on, as a uint8 mask.

        This replaces the free-space mask the room analyser produced from
        colour and edges. It is not "floor minus detected objects" — it is the
        pixels the model called floor, so anything standing on the floor is
        excluded by never having been floor in the first place.
        """
        if segmentation is None or not self._id2label:
            return None
        try:
            ids = self._ids_for(STANDABLE_LABELS)
            if not ids:
                return None
            mask = np.isin(segmentation, ids).astype(np.uint8) * 255
            return _clean(mask, MIN_REGION_FRACTION)
        except Exception as exc:
            logger.warning("Standable mask failed (non-fatal): %s", exc)
            return None

    def contact_mask(self, segmentation: np.ndarray, reach_px: int = 4) -> np.ndarray | None:
        """Where furniture meets the visible floor, as a uint8 mask.

        The floor under a sofa cannot be seen, so its area cannot be read
        off the photo directly. What can be seen is the line where the sofa
        stops and floor begins: furniture pixels with standable floor just
        below them. Projected onto the floor plane that line is the true
        front edge of the footprint, and the floor behind it up to the next
        visible floor is the footprint itself.
        """
        if segmentation is None or not self._id2label:
            return None
        try:
            furniture = self._ids_for(FURNITURE_LABELS)
            floor = self._ids_for(STANDABLE_LABELS)
            if not furniture or not floor:
                return None
            occupier = np.isin(segmentation, furniture)
            standable = np.isin(segmentation, floor)
            # A furniture pixel counts as contact when floor lies within
            # `reach_px` rows beneath it: shift the floor mask up and OR.
            below = np.zeros_like(standable)
            for k in range(1, reach_px + 1):
                below[:-k] |= standable[k:]
            contact = (occupier & below).astype(np.uint8) * 255
            return contact if contact.any() else None
        except Exception as exc:
            logger.warning("Contact mask failed (non-fatal): %s", exc)
            return None

    def wall_spans(self, segmentation: np.ndarray, horizon_row: float) -> np.ndarray | None:
        """Rows where walls meet the ceiling and the floor, one pair per column.

        Returns an Nx2 array of ``(ceiling_row, floor_row)``: the first wall
        row below the ceiling and the first floor row below the wall, for each
        sampled column where a single wall runs uninterrupted from ceiling to
        floor across the horizon. Those two rows, with a typical ceiling
        height, give the camera's height (see
        `camera_pose.estimate_camera_height_from_walls`).

        Columns are rejected rather than guessed at: no ceiling or no floor in
        view, a span that does not straddle the horizon, or anything other
        than wall standing between the two — a sofa against the wall hides
        the floor line, and measuring to its base instead would read the wall
        as nearer than it is. None when no column qualifies.
        """
        if segmentation is None or not self._id2label or horizon_row is None:
            return None
        try:
            ceiling = np.isin(segmentation, self._ids_for(frozenset({"ceiling"})))
            floor = np.isin(segmentation, self._ids_for(STANDABLE_LABELS))
            wall = np.isin(segmentation, self._ids_for(WALL_LIKE_LABELS))
            height, width = segmentation.shape[:2]
            horizon = int(round(float(horizon_row)))
            if not 0 < horizon < height - 1:
                return None

            spans: list[tuple[int, int]] = []
            # The outer tenth on each side is usually side wall seen at a
            # steep angle, or lens edge; the middle is where walls face us.
            for col in range(int(width * 0.1), int(width * 0.9), SPAN_COLUMN_STEP_PX):
                ceiling_rows = np.flatnonzero(ceiling[:horizon, col])
                floor_rows = np.flatnonzero(floor[horizon:, col])
                if ceiling_rows.size == 0 or floor_rows.size == 0:
                    continue
                top = int(ceiling_rows[-1]) + 1            # first row below the ceiling
                bottom = horizon + int(floor_rows[0])      # first floor row below the wall
                if bottom - top < MIN_SPAN_PX:
                    continue
                if wall[top:bottom, col].mean() < MIN_WALL_SHARE:
                    continue
                spans.append((top, bottom))
            return np.array(spans, dtype=float) if spans else None
        except Exception as exc:
            logger.warning("Wall spans failed (non-fatal): %s", exc)
            return None

    def summary(self, segmentation: np.ndarray, limit: int = 6) -> list[tuple[str, float]]:
        """The largest classes present, for logging and debugging."""
        if segmentation is None or not self._id2label:
            return []
        ids, counts = np.unique(segmentation, return_counts=True)
        order = np.argsort(-counts)[:limit]
        total = float(segmentation.size)
        return [
            (self._id2label.get(int(ids[i]), str(ids[i])), float(counts[i]) / total)
            for i in order
        ]


def _clean(mask: np.ndarray, min_fraction: float) -> np.ndarray:
    """Drop specks and close pinholes left by per-pixel classification.

    Semantic boundaries are ragged at this resolution; a single stray pixel of
    "floor" inside a sofa is not somewhere to stand, and a pinhole of "cushion"
    in open floor should not split a region in two.
    """
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (7, 7))
    mask = cv2.morphologyEx(mask, cv2.MORPH_OPEN, kernel)
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    min_area = int(mask.size * min_fraction)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    cleaned = np.zeros_like(mask)
    for label in range(1, count):
        if stats[label, cv2.CC_STAT_AREA] >= min_area:
            cleaned[labels == label] = 255
    return cleaned
