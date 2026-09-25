"""
Room style analysis — the colour and lighting evidence behind a recommendation.

CLIP alone answers "does this product look like it belongs in a room like
this?", which is a style judgement over the whole photo. It says nothing about
whether a piece suits *this* room's palette or *this* room's light, so on its
own it tends to return whatever is visually generic.

This module extracts the two signals CLIP does not model:

  * palette  — the dominant colours of the surfaces furniture sits against
               (floor and walls), not of the whole photo, so clutter and
               people do not drive the match.
  * lighting — overall brightness and warmth, which decide whether a piece
               should contrast with the room or blend into it.

Colours are compared in CIE Lab, where euclidean distance approximates
perceived difference; RGB distance would rate a navy and a brown as similar
because it only measures signal, not perception.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any, Final, Sequence

import cv2
import numpy as np

logger = logging.getLogger(__name__)

#: Number of dominant colours extracted from the room's surfaces.
PALETTE_SIZE: Final[int] = 4

#: Pixels sampled for clustering. k-means over a full 1280x853 image is far
#: slower than the result justifies.
SAMPLE_PIXELS: Final[int] = 12_000

#: Lab distance beyond which two colours read as unrelated. Roughly the
#: distance between mid-grey and a saturated primary.
MAX_LAB_DISTANCE: Final[float] = 90.0

#: A room darker than this is treated as dim, and lighter furniture is
#: preferred so the piece does not disappear into the shadows.
DIM_ROOM_LUMA: Final[float] = 0.40
BRIGHT_ROOM_LUMA: Final[float] = 0.68


@dataclass
class RoomStyle:
    """Colour and lighting summary of a room photo."""

    #: Dominant surface colours as RGB 0-255, most prominent first.
    palette: list[tuple[int, int, int]] = field(default_factory=list)
    #: Same colours in CIE Lab, for perceptual distance.
    palette_lab: Any = None
    #: Mean luminance of the room, 0 (black) to 1 (white).
    luminance: float = 0.5
    #: Warmth, -1 (cool/blue) to +1 (warm/orange).
    warmth: float = 0.0
    #: Whether the palette came from detected surfaces or the whole frame.
    surfaces_detected: bool = False

    def to_dict(self) -> dict[str, Any]:
        return {
            "palette": [list(c) for c in self.palette],
            "luminance": round(self.luminance, 4),
            "warmth": round(self.warmth, 4),
            "surfaces_detected": self.surfaces_detected,
        }


def analyze_room_style(
    image_bgr: np.ndarray,
    *,
    floor_mask: np.ndarray | None = None,
    wall_boxes: Sequence[Any] = (),
) -> RoomStyle:
    """Palette and lighting of a room. Never raises — falls back to defaults."""
    try:
        return _analyze(image_bgr, floor_mask, wall_boxes)
    except Exception as exc:
        logger.warning("Room style analysis failed (non-fatal): %s", exc)
        return RoomStyle()


def _analyze(
    image_bgr: np.ndarray,
    floor_mask: np.ndarray | None,
    wall_boxes: Sequence[Any],
) -> RoomStyle:
    if image_bgr is None or image_bgr.ndim != 3:
        return RoomStyle()

    height, width = image_bgr.shape[:2]
    mask, surfaces_detected = _surface_mask(height, width, floor_mask, wall_boxes)

    pixels = image_bgr[mask > 0] if mask is not None else image_bgr.reshape(-1, 3)
    if len(pixels) < 64:
        pixels = image_bgr.reshape(-1, 3)
        surfaces_detected = False

    if len(pixels) > SAMPLE_PIXELS:
        idx = np.random.default_rng(0).choice(len(pixels), SAMPLE_PIXELS, replace=False)
        pixels = pixels[idx]

    palette_bgr = _dominant_colours(pixels.astype(np.float32), PALETTE_SIZE)
    palette_rgb = [(int(c[2]), int(c[1]), int(c[0])) for c in palette_bgr]

    return RoomStyle(
        palette=palette_rgb,
        palette_lab=_to_lab(np.array(palette_bgr, dtype=np.float32)),
        luminance=_mean_luminance(pixels),
        warmth=_warmth(pixels),
        surfaces_detected=surfaces_detected,
    )


def _surface_mask(
    height: int,
    width: int,
    floor_mask: np.ndarray | None,
    wall_boxes: Sequence[Any],
) -> tuple[np.ndarray | None, bool]:
    """Pixels belonging to floor and walls — what furniture sits against."""
    mask = np.zeros((height, width), np.uint8)
    found = False

    if floor_mask is not None:
        try:
            floor = np.asarray(floor_mask)
            if floor.shape[:2] == (height, width):
                mask[floor > 0] = 255
                found = True
        except Exception:
            pass

    for box in wall_boxes or ():
        try:
            x, y = int(box.x), int(box.y)
            w, h = int(box.w), int(box.h)
            x0, y0 = max(0, x), max(0, y)
            x1, y1 = min(width, x + w), min(height, y + h)
            if x1 > x0 and y1 > y0:
                mask[y0:y1, x0:x1] = 255
                found = True
        except Exception:
            continue

    if not found:
        return None, False
    return mask, True


def _dominant_colours(pixels: np.ndarray, k: int) -> np.ndarray:
    """k-means cluster centres, ordered by cluster size."""
    k = max(1, min(k, len(pixels)))
    criteria = (cv2.TERM_CRITERIA_EPS + cv2.TERM_CRITERIA_MAX_ITER, 12, 1.0)
    _compactness, labels, centres = cv2.kmeans(
        pixels, k, None, criteria, 3, cv2.KMEANS_PP_CENTERS
    )
    counts = np.bincount(labels.ravel(), minlength=k)
    return centres[np.argsort(-counts)]


def _to_lab(colours_bgr: np.ndarray) -> np.ndarray:
    """BGR 0-255 to CIE Lab, shaped (n, 3)."""
    patch = np.clip(colours_bgr, 0, 255).astype(np.uint8).reshape(-1, 1, 3)
    return cv2.cvtColor(patch, cv2.COLOR_BGR2LAB).reshape(-1, 3).astype(np.float32)


def _mean_luminance(pixels_bgr: np.ndarray) -> float:
    weights = np.array([0.0722, 0.7152, 0.2126], dtype=np.float32)  # BGR order
    return float(np.clip((pixels_bgr.astype(np.float32) @ weights).mean() / 255.0, 0.0, 1.0))


def _warmth(pixels_bgr: np.ndarray) -> float:
    """Red-vs-blue balance, as a stand-in for colour temperature."""
    mean = pixels_bgr.astype(np.float32).mean(axis=0)
    blue, red = float(mean[0]), float(mean[2])
    total = blue + red
    if total <= 1e-6:
        return 0.0
    return float(np.clip((red - blue) / total * 2.0, -1.0, 1.0))


# ── Scoring helpers ────────────────────────────────────────────────────────


def colour_harmony_score(product_bgr: Sequence[float], style: RoomStyle) -> float:
    """
    How well a product's dominant colour sits with the room palette, 0-1.

    Scored on distance to the *nearest* palette entry rather than the average:
    a piece only has to agree with one of the room's surfaces to look at home,
    and averaging would penalise a dark wood in a room with pale walls and a
    dark floor.
    """
    if style.palette_lab is None or len(style.palette_lab) == 0:
        return 0.5
    try:
        product_lab = _to_lab(np.array([product_bgr], dtype=np.float32))[0]
        distances = np.linalg.norm(style.palette_lab - product_lab, axis=1)
        nearest = float(distances.min())
        return float(np.clip(1.0 - nearest / MAX_LAB_DISTANCE, 0.0, 1.0))
    except Exception:
        return 0.5


def lighting_score(product_luma: float, style: RoomStyle) -> float:
    """
    How well a product's tone suits the room's light, 0-1.

    Dim rooms want lighter pieces and bright rooms tolerate darker ones, so
    the ideal tone is the opposite of the room's own: furniture that matches
    the ambient level exactly tends to disappear into it.
    """
    try:
        if style.luminance <= DIM_ROOM_LUMA:
            ideal = 0.62
        elif style.luminance >= BRIGHT_ROOM_LUMA:
            ideal = 0.42
        else:
            ideal = 0.52
        return float(np.clip(1.0 - abs(float(product_luma) - ideal) / 0.6, 0.0, 1.0))
    except Exception:
        return 0.5


#: Colour clash is judged on hue and saturation only (Lab a/b), never on
#: lightness. Lightness is the lighting rule's job, and mixing them makes the
#: two contradict: a pale sofa in a dark room is the *right* answer for
#: lighting yet is far from the room in full Lab distance.
#:
#: A piece clashes when it is coloured (chroma above the neutral band) and
#: its hue sits far from every surface in the room. Neutrals such as white,
#: grey and black go with anything, so they are never rejected here. Looser
#: when the palette came from the whole frame, where clutter and people
#: pollute it.
#:
#: The numbers are small because the catalogue is: its dominant colours run
#: from chroma 0 to 23 with a median of 3, so a scale meant for saturated
#: paint would never fire. They were set against real room palettes, where
#: this separates warm wood from a cool grey room and leaves neutral rooms alone.
NEUTRAL_CHROMA: Final[float] = 6.0
COLOUR_REJECT_AB: Final[float] = 12.0
COLOUR_REJECT_AB_LOOSE: Final[float] = 18.0

#: In a dim room furniture must be at least this much lighter than the room,
#: and never darker than the floor below. A piece as dark as its surroundings
#: is lost in them, which is what "dark furniture in a dark room" describes.
DIM_ROOM_MIN_LUMA: Final[float] = 0.30
DIM_ROOM_MARGIN: Final[float] = 0.15


def compatibility(
    product_bgr: Sequence[float], product_luma: float, style: RoomStyle,
) -> tuple[bool, str | None]:
    """Whether a piece may be recommended for this room at all.

    Returns (ok, reason). `reason` is "lighting" or "colour" for a rejection.
    Scoring ranks what passes; this removes what should never be shown, so a
    strong style match cannot carry a piece that clashes with the room.

    Lighting is checked first: a dim room rejects furniture that is not clearly
    lighter than it. Colour then rejects pieces far from every surface colour.
    A room with no usable evidence (defaults, no palette) rejects nothing.
    """
    try:
        if style.palette_lab is not None and len(style.palette_lab) > 0:
            if style.luminance <= DIM_ROOM_LUMA:
                floor = max(DIM_ROOM_MIN_LUMA, style.luminance + DIM_ROOM_MARGIN)
                if float(product_luma) < floor:
                    return False, "lighting"

            limit = COLOUR_REJECT_AB if style.surfaces_detected else COLOUR_REJECT_AB_LOOSE
            product_lab = _to_lab(np.array([product_bgr], dtype=np.float32))[0]
            # OpenCV stores a and b offset by 128, so chroma is measured from
            # there; differences between colours are unaffected by the offset.
            chroma = float(np.hypot(product_lab[1] - 128.0, product_lab[2] - 128.0))
            if chroma > NEUTRAL_CHROMA:
                nearest = float(
                    np.linalg.norm(style.palette_lab[:, 1:] - product_lab[1:], axis=1).min()
                )
                if nearest > limit:
                    return False, "colour"
    except Exception:
        pass
    return True, None


def dominant_product_colour(image_rgb: np.ndarray) -> tuple[tuple[float, float, float], float]:
    """
    A catalog image's dominant furniture colour (BGR) and its luminance.

    Catalog shots are mostly white studio background, so near-white and
    near-black pixels are dropped first; clustering without that returns
    "white" for almost every product.
    """
    try:
        arr = np.asarray(image_rgb)
        if arr.ndim != 3:
            return (128.0, 128.0, 128.0), 0.5
        bgr = arr[:, :, ::-1].astype(np.float32)
        flat = bgr.reshape(-1, 3)

        luma = flat @ np.array([0.0722, 0.7152, 0.2126], dtype=np.float32)
        keep = flat[(luma > 28) & (luma < 232)]
        if len(keep) < 64:
            keep = flat
        if len(keep) > SAMPLE_PIXELS:
            idx = np.random.default_rng(0).choice(len(keep), SAMPLE_PIXELS, replace=False)
            keep = keep[idx]

        centre = _dominant_colours(keep, 3)[0]
        centre_luma = float(centre @ np.array([0.0722, 0.7152, 0.2126], dtype=np.float32)) / 255.0
        return (float(centre[0]), float(centre[1]), float(centre[2])), centre_luma
    except Exception:
        return (128.0, 128.0, 128.0), 0.5
