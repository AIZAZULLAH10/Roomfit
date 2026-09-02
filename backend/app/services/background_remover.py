"""
Background Remover — strips the studio/plain background from catalog
product photos so they can be composited onto a room photo without a
visible box around them. Uses rembg (U2-Net), pretrained — no training
needed. Cutouts are cached to disk since the 480 catalog images never
change at runtime.
"""

import logging
from pathlib import Path

from PIL import Image

logger = logging.getLogger(__name__)

_CUTOUT_DIR = Path(__file__).resolve().parents[2] / "storage" / "cutouts"


class BackgroundRemover:
    def __init__(self) -> None:
        self._session = None

    def _load(self) -> None:
        if self._session is not None:
            return
        from rembg import new_session
        self._session = new_session("u2net")
        logger.info("BackgroundRemover: rembg u2net session ready.")

    def remove_background(self, image: Image.Image) -> Image.Image:
        """Returns an RGBA image with the background made transparent."""
        self._load()
        from rembg import remove
        return remove(image, session=self._session)

    def get_cutout_cached(self, product_id: int, source_path: Path) -> Image.Image:
        """
        Returns a background-removed RGBA cutout for a catalog product,
        reusing a cached PNG on disk if one already exists.
        """
        _CUTOUT_DIR.mkdir(parents=True, exist_ok=True)
        cache_path = _CUTOUT_DIR / f"{product_id}.png"

        if cache_path.exists():
            return Image.open(cache_path).convert("RGBA")

        source = Image.open(source_path).convert("RGB")
        cutout = self.remove_background(source)
        cutout.save(cache_path)
        return cutout

    @property
    def is_available(self) -> bool:
        try:
            import rembg  # noqa: F401
            return True
        except ImportError:
            return False
