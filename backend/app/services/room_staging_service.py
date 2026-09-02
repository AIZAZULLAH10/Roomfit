"""
Room Staging Service — composites a background-removed furniture cutout
directly into the uploaded room photo, inside the largest detected
placeable (empty floor) zone. Produces a new preview image; the user's
original upload is never modified.
"""

import logging
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

logger = logging.getLogger(__name__)


class RoomStagingService:
    def __init__(self, background_remover) -> None:
        self._bg_remover = background_remover

    def stage_recommendation(
        self,
        room_image: Image.Image,
        zone_box: dict,
        product_id: int,
        product_image_path: Path,
    ) -> Image.Image:
        """Convenience wrapper: gets the (cached) background-removed cutout
        for a catalog product, then composites it into the room photo."""
        cutout = self._bg_remover.get_cutout_cached(product_id, product_image_path)
        return self.stage_product(room_image, zone_box, cutout)

    def stage_product(
        self,
        room_image: Image.Image,
        zone_box: dict,
        cutout: Image.Image,
        margin_ratio: float = 0.08,
    ) -> Image.Image:
        """
        Pastes `cutout` (RGBA, background-removed) into `room_image` inside
        `zone_box` ({"x","y","w","h"}), anchored to the bottom of the zone
        (so the item appears to stand on the floor), with a soft drop
        shadow for realism. Returns a new composited RGB image.
        """
        room = room_image.convert("RGB").copy()
        zx, zy, zw, zh = zone_box["x"], zone_box["y"], zone_box["w"], zone_box["h"]

        # Shrink target area slightly so the item doesn't touch zone edges
        pad_w = int(zw * margin_ratio)
        pad_h = int(zh * margin_ratio)
        target_w = max(1, zw - 2 * pad_w)
        target_h = max(1, zh - 2 * pad_h)

        # Trim transparent border around the cutout so scaling isn't skewed
        # by empty margin baked into the source photo.
        cutout = self._trim_transparent(cutout)

        # Scale cutout to fit within target box, preserving aspect ratio
        scale = min(target_w / cutout.width, target_h / cutout.height)
        new_w = max(1, int(cutout.width * scale))
        new_h = max(1, int(cutout.height * scale))
        resized = cutout.resize((new_w, new_h), Image.LANCZOS)

        # Anchor: horizontally centered in the zone, bottom-aligned (stands on floor)
        paste_x = zx + pad_w + (target_w - new_w) // 2
        paste_y = zy + zh - pad_h - new_h

        # Soft elliptical drop shadow beneath the item for grounding
        shadow_layer = Image.new("RGBA", room.size, (0, 0, 0, 0))
        shadow_draw = ImageDraw.Draw(shadow_layer)
        shadow_w = int(new_w * 0.8)
        shadow_h = max(6, int(new_h * 0.08))
        shadow_cx = paste_x + new_w // 2
        shadow_cy = paste_y + new_h - shadow_h // 2
        shadow_draw.ellipse(
            [shadow_cx - shadow_w // 2, shadow_cy - shadow_h // 2,
             shadow_cx + shadow_w // 2, shadow_cy + shadow_h // 2],
            fill=(0, 0, 0, 90),
        )
        shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(radius=max(3, shadow_h // 2)))

        composed = room.convert("RGBA")
        composed = Image.alpha_composite(composed, shadow_layer)
        composed.paste(resized, (paste_x, paste_y), resized)

        return composed.convert("RGB")

    @staticmethod
    def _trim_transparent(image: Image.Image) -> Image.Image:
        arr = np.array(image)
        if arr.shape[-1] != 4:
            return image
        alpha = arr[:, :, 3]
        rows = np.any(alpha > 10, axis=1)
        cols = np.any(alpha > 10, axis=0)
        if not rows.any() or not cols.any():
            return image
        y0, y1 = np.where(rows)[0][[0, -1]]
        x0, x1 = np.where(cols)[0][[0, -1]]
        return image.crop((int(x0), int(y0), int(x1) + 1, int(y1) + 1))
