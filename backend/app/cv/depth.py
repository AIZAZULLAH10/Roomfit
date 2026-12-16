"""
Monocular depth, used for one thing: deciding what is in front of what.

Furniture is composited over the room photo, so without depth it is painted
on top of everything — a sofa nearer the camera than the placement point is
drawn over, and the illusion collapses. The photo carries no depth, so it has
to be inferred.

MiDaS returns *relative inverse depth*: larger means nearer, but the scale and
offset are arbitrary and change from photo to photo. That is enough here and
only here. Occlusion is a comparison — is this pixel nearer than that one —
and a monotonic function of depth answers it without needing metres.

It is not enough for anything else, and two things were tried and rejected
before this module was written:

  * Recovering the horizon from the depth map. On a floor plane MiDaS
    disparity is affine in image row, D = A*v + B, and the horizon is where
    depth goes to infinity — where D equals MiDaS's own offset. That offset is
    one of three unknowns behind two observable coefficients, so the horizon
    is not identifiable. This is the usual monocular scale ambiguity; no
    amount of fitting escapes it.

  * Classifying floor against furniture by deviation from the floor's depth
    trend. Measured on a real photo, bare floor deviated 6.75 sigma while a
    sofa deviated 5.11, so no threshold separates them.

So this module deliberately does less than a depth map suggests it could.
Everything here is non-fatal: no depth means the previous behaviour, which is
furniture drawn in front, exactly as before.
"""

from __future__ import annotations

import builtins
import contextlib
import logging
import threading
from pathlib import Path
from typing import Any, Final

import cv2
import numpy as np

logger = logging.getLogger(__name__)

#: torch.hub identifiers. The small model is used because occlusion needs
#: ordering rather than precision, and it runs in about 0.2s on CPU against
#: roughly 2s for the DPT variants.
_REPO: Final[str] = "intel-isl/MiDaS"
_MODEL: Final[str] = "MiDaS_small"

#: Depth is inferred at this width. MiDaS resizes to 256 internally, so a
#: larger input costs time without adding detail; the mask is upsampled back.
INFERENCE_WIDTH: Final[int] = 640

#: How much nearer than the furniture a pixel must be before it is treated as
#: occluding, as a fraction of the photo's depth range. Without a margin,
#: noise around the placement depth speckles the mask.
OCCLUSION_MARGIN: Final[float] = 0.04

#: Specks smaller than this fraction of the frame are depth noise, not
#: furniture standing in front of anything.
MIN_OCCLUDER_FRACTION: Final[float] = 0.0008


#: What `torch.hub` must find on disk for MiDaS_small to load without going
#: to the network. MiDaS's own constructor calls torch.hub.load a second time
#: for the EfficientNet backbone, so there are two repositories, plus the
#: trained weights it downloads into `checkpoints/`.
_HUB_REPOS: Final[tuple[tuple[str, str], ...]] = (
    ("intel-isl", "MiDaS"),
    ("rwightman", "gen-efficientnet-pytorch"),
)
_WEIGHTS_FILE: Final[str] = "midas_v21_small_256.pt"


def missing_local_dependencies(hub_dir: str | Path) -> list[str]:
    """What MiDaS_small needs that is not already in the torch.hub cache.

    Empty means it can load with no download and no prompt. Looks at files
    only: no torch import, no network, and nothing is created.

    A repository that torch.hub already downloaded counts as trusted, so a
    cached repo never triggers the "do you trust this repository" question;
    an absent one would, and that question blocks forever on a console.
    """
    hub = Path(hub_dir)
    missing: list[str] = []
    for owner, name in _HUB_REPOS:
        if not any((hub / f"{owner}_{name}_{ref}").is_dir() for ref in ("main", "master")):
            missing.append(f"repository {owner}/{name}")
    if not (hub / "checkpoints" / _WEIGHTS_FILE).is_file():
        missing.append(f"weights {_WEIGHTS_FILE}")
    return missing


@contextlib.contextmanager
def _offline_hub():
    """Make torch.hub unable to prompt or touch the network while a model loads.

    Everything it needs is already on disk (checked first), so these are
    belt and braces: with them a surprise cannot hang a scan. `urlopen` raising
    URLError is the documented "no internet" path, which makes torch.hub fall
    back to the cached repository instead of asking GitHub which branch is
    the default (a request with no timeout).
    """
    import torch.hub as hub
    from urllib.error import URLError

    def no_network(*args, **kwargs):
        raise URLError("network access is disabled while loading the depth model")

    def no_download(*args, **kwargs):
        raise RuntimeError("downloads are disabled while loading the depth model")

    def no_prompt(*args, **kwargs):
        raise EOFError("interactive prompts are disabled while loading the depth model")

    saved = (hub.urlopen, hub.download_url_to_file, builtins.input)
    hub.urlopen, hub.download_url_to_file, builtins.input = no_network, no_download, no_prompt
    try:
        yield
    finally:
        hub.urlopen, hub.download_url_to_file, builtins.input = saved


class DepthEstimator:
    """Lazily loaded MiDaS wrapper. Safe to construct when unused."""

    def __init__(self) -> None:
        self._model: Any = None
        self._transform: Any = None
        self._failed = False
        self._reported_missing = False
        self._lock = threading.Lock()

    def _ensure_loaded(self) -> bool:
        """Load the model once, on first real use — and only from local files.

        A scan must never wait on a download or a question. The first
        version called torch.hub.load directly: with the second repository
        missing it asked "do you trust this repository?" on the console and
        waited for a keypress, holding up every scan for as long as it took
        someone to notice. Now the files are checked first; if anything is
        absent the answer is "no depth" at once, and the scan carries on
        without an occlusion layer, as it does whenever depth is unavailable.
        The files are looked at again on later scans, so adding them (and
        restarting nothing) is enough to turn depth on.
        """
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
                import torch

                missing = missing_local_dependencies(torch.hub.get_dir())
                if missing:
                    if not self._reported_missing:
                        logger.warning(
                            "Depth model unavailable (non-fatal): not downloaded (%s); "
                            "occlusion is off.", ", ".join(missing))
                        self._reported_missing = True
                    return False

                with _offline_hub():
                    model = torch.hub.load(_REPO, _MODEL, trust_repo=True)
                    model.eval()
                    transforms = torch.hub.load(_REPO, "transforms", trust_repo=True)
                self._model = model
                self._transform = transforms.small_transform
                logger.info("MiDaS depth model loaded.")
                return True
            except Exception as exc:
                logger.warning("Depth model unavailable (non-fatal): %s", exc)
                self._failed = True
                return False

    def disparity(self, image_bgr: np.ndarray) -> np.ndarray | None:
        """Relative inverse depth for a photo — larger is nearer.

        Returned at the photo's own resolution. None when depth is
        unavailable, which callers must treat as "no occlusion information".
        """
        if image_bgr is None or image_bgr.ndim != 3:
            return None
        if not self._ensure_loaded():
            return None
        try:
            import torch

            height, width = image_bgr.shape[:2]
            small = image_bgr
            if width > INFERENCE_WIDTH:
                scale = INFERENCE_WIDTH / width
                small = cv2.resize(
                    image_bgr, (INFERENCE_WIDTH, max(1, int(height * scale))),
                    interpolation=cv2.INTER_AREA,
                )
            rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
            with torch.no_grad():
                prediction = self._model(self._transform(rgb))
                resized = torch.nn.functional.interpolate(
                    prediction.unsqueeze(1), size=(height, width),
                    mode="bicubic", align_corners=False,
                )
            return resized.squeeze().cpu().numpy()
        except Exception as exc:
            logger.warning("Depth inference failed (non-fatal): %s", exc)
            return None


def occlusion_mask(
    disparity: np.ndarray,
    placement_px: tuple[float, float],
    *,
    floor_mask: np.ndarray | None = None,
) -> np.ndarray | None:
    """Pixels that should be drawn over furniture standing at `placement_px`.

    A pixel occludes when it is nearer than the placement point. Bare floor is
    excluded regardless: floor nearer than the furniture projects *below* it
    and so never overlaps its silhouette, whereas including it would paint a
    stripe of carpet across the furniture's base.

    Returns a uint8 mask, 255 where the photo should win. None when there is
    nothing to occlude with.
    """
    if disparity is None:
        return None
    try:
        height, width = disparity.shape[:2]
        x = int(round(min(max(placement_px[0], 0), width - 1)))
        y = int(round(min(max(placement_px[1], 0), height - 1)))

        finite = disparity[np.isfinite(disparity)]
        if finite.size == 0:
            return None
        spread = float(finite.max() - finite.min())
        if spread <= 0:
            return None

        # Sampled over a small patch: one pixel of a noisy depth map is a poor
        # stand-in for where the furniture actually is.
        patch = disparity[max(0, y - 4):y + 5, max(0, x - 4):x + 5]
        here = float(np.median(patch)) if patch.size else float(disparity[y, x])

        nearer = disparity > (here + spread * OCCLUSION_MARGIN)
        if floor_mask is not None and floor_mask.shape[:2] == disparity.shape[:2]:
            nearer &= floor_mask <= 127

        mask = (nearer.astype(np.uint8)) * 255
        mask = cv2.morphologyEx(
            mask, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (5, 5)),
        )
        mask = _drop_specks(mask, int(height * width * MIN_OCCLUDER_FRACTION))
        if not mask.any():
            return None
        return mask
    except Exception as exc:
        logger.warning("Occlusion mask failed (non-fatal): %s", exc)
        return None


def _drop_specks(mask: np.ndarray, min_area: int) -> np.ndarray:
    """Remove components too small to be furniture."""
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    cleaned = np.zeros_like(mask)
    for label in range(1, count):
        if stats[label, cv2.CC_STAT_AREA] >= min_area:
            cleaned[labels == label] = 255
    return cleaned


def occlusion_layer(image_bgr: np.ndarray, mask: np.ndarray) -> np.ndarray | None:
    """The photo's own pixels where `mask` is set, transparent elsewhere.

    Drawn over the 3D viewer, this reinstates whatever stands between the
    camera and the furniture. Taking the pixels from the photo rather than
    re-rendering them means the occluders match the room exactly — they are
    the room.
    """
    if image_bgr is None or mask is None:
        return None
    try:
        rgba = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2BGRA)
        # Feather the edge so the cut does not read as a sticker.
        alpha = cv2.GaussianBlur(mask, (5, 5), 0)
        rgba[:, :, 3] = alpha
        return rgba
    except Exception as exc:
        logger.warning("Occlusion layer failed (non-fatal): %s", exc)
        return None
