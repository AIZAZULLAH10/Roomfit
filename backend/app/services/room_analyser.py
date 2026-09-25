"""
Room Analyser — v4 (strict structural zones)
────────────────────────────────────────────
Detects and visually marks:
  1. FLOOR           — ground surface (where furniture sits)
  2. WALLS           — large low-texture vertical surfaces above floor
  3. WINDOWS         — bright framed openings with wall contrast
  4. DOORS           — tall floor-connected openings with frame edges
  5. PLACEABLE SPACE — open floor area suitable for furniture
  6. BLOCKED ZONE    — in front of windows / doors / objects

v4 focus: walls / windows / doors use STRICT acceptance rules.
Prefer missing a weak detection over a false positive — these zones
are the geometric base for later furniture recommendations.
"""

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# ── Overlay colours (BGR) ──────────────────────────────────────────────────
CLR_FLOOR     = (144, 238, 144)   # light green
CLR_WALL      = (255,   0,   0)   # blue
CLR_WINDOW    = (  0, 255, 255)   # yellow
CLR_DOOR      = (  0,   0, 255)   # red (blocked)
CLR_PLACEABLE = (  0, 255,   0)   # green
CLR_BLOCKED   = (  0,   0, 255)   # red

ALPHA_FLOOR     = 0.18
ALPHA_WALL      = 0.15
ALPHA_WINDOW    = 0.35
ALPHA_DOOR      = 0.28
ALPHA_PLACEABLE = 0.25
ALPHA_BLOCKED   = 0.22

FONT            = cv2.FONT_HERSHEY_SIMPLEX
LABEL_THICKNESS = 2
LABEL_PAD       = 6


@dataclass
class RegionBox:
    x: int
    y: int
    w: int
    h: int

    def to_dict(self):
        return {"x": self.x, "y": self.y, "w": self.w, "h": self.h}

    @property
    def area(self):
        return self.w * self.h

    @property
    def center(self):
        return (self.x + self.w // 2, self.y + self.h // 2)


@dataclass
class RoomRegions:
    floor:            RegionBox | None = None
    walls:            list[RegionBox]  = field(default_factory=list)
    windows:          list[RegionBox]  = field(default_factory=list)
    doors:            list[RegionBox]  = field(default_factory=list)
    placeable_spaces: list[RegionBox]  = field(default_factory=list)
    blocked_zones:    list[RegionBox]  = field(default_factory=list)
    # Pixel masks (not serialised in summary()) — used by FloorMetrology.
    floor_mask:       object | None    = None
    placeable_masks:  list             = field(default_factory=list)

    def summary(self):
        return {
            "floor_detected":        self.floor is not None,
            "wall_count":            len(self.walls),
            "window_count":          len(self.windows),
            "door_count":            len(self.doors),
            "placeable_space_count": len(self.placeable_spaces),
            "blocked_zone_count":    len(self.blocked_zones),
            "floor":                 self.floor.to_dict() if self.floor else None,
            "walls":                 [r.to_dict() for r in self.walls],
            "windows":               [r.to_dict() for r in self.windows],
            "doors":                 [r.to_dict() for r in self.doors],
            "placeable_spaces":      [r.to_dict() for r in self.placeable_spaces],
            "blocked_zones":         [r.to_dict() for r in self.blocked_zones],
        }


class RoomAnalyser:
    """
    Analyses a room image and paints region overlays.
    Single responsibility: detection + drawing only.
    """

    def analyse(
        self,
        image: np.ndarray,
        object_boxes: list[RegionBox] | None = None,
        object_polygons: list | None = None,
    ) -> tuple[np.ndarray, RoomRegions]:
        """Detect room regions.

        `object_polygons` are YOLO segmentation outlines, one per detection
        where available. They are strictly better than the boxes for deciding
        what floor is occupied: a box around an armchair claims the floor at
        its corners too, which is exactly the floor something else could
        stand on.
        """
        h, w    = image.shape[:2]
        annotated = image.copy()
        regions   = RoomRegions()
        object_boxes = object_boxes or []

        floor_mask, floor_box      = self._detect_floor(image, h, w)
        wall_masks, wall_boxes     = self._detect_walls(image, h, w, floor_box)
        window_masks, window_boxes = self._detect_windows(image, h, w)
        door_masks, door_boxes     = self._detect_doors(image, h, w, wall_boxes, floor_box)

        # Structural cleanup: a wall must not be mostly a door or window
        wall_masks, wall_boxes = self._subtract_overlaps(
            wall_masks, wall_boxes, door_boxes + window_boxes, iou_limit=0.35
        )
        block_masks, block_boxes   = self._detect_blocked(h, w, window_boxes, door_boxes, object_boxes, floor_box)
        place_masks, place_boxes   = self._detect_placeable(
            image, h, w, floor_mask, block_boxes, object_boxes=object_boxes,
            object_polygons=object_polygons,
        )

        # Paint overlays bottom-up
        if floor_mask is not None:
            annotated = _paint_mask(annotated, floor_mask, CLR_FLOOR, ALPHA_FLOOR)
        for m in wall_masks:
            annotated = _paint_mask(annotated, m, CLR_WALL, ALPHA_WALL)
        for m in door_masks:
            annotated = _paint_mask(annotated, m, CLR_DOOR, ALPHA_DOOR)
        for m in place_masks:
            annotated = _paint_mask(annotated, m, CLR_PLACEABLE, ALPHA_PLACEABLE)
        for m in block_masks:
            annotated = _paint_mask(annotated, m, CLR_BLOCKED, ALPHA_BLOCKED)
        for m in window_masks:
            annotated = _paint_mask(annotated, m, CLR_WINDOW, ALPHA_WINDOW)

        # Draw boxes + labels
        if floor_box:
            _draw_label_safe(annotated, floor_box, CLR_FLOOR, "Floor", h, w, at_corner=True)
        for box in wall_boxes:
            _draw_box(annotated, box, CLR_WALL, thickness=2)
            _draw_label_safe(annotated, box, CLR_WALL, "Wall", h, w, at_corner=True)
        for box in window_boxes:
            _draw_box(annotated, box, CLR_WINDOW, thickness=3)
            _draw_label_safe(annotated, box, CLR_WINDOW, "Window (avoid)", h, w, at_corner=True)
        for box in door_boxes:
            _draw_box(annotated, box, CLR_DOOR, thickness=3)
            _draw_label_safe(annotated, box, CLR_DOOR, "Door (Blocked)", h, w, at_corner=True)
        for idx, (box, m) in enumerate(zip(place_boxes, place_masks)):
            # Draw precise polygon contour overlay
            contours, _ = cv2.findContours(m, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            overlay = annotated.copy()
            cv2.drawContours(overlay, contours, -1, CLR_PLACEABLE, -1)
            annotated = cv2.addWeighted(overlay, ALPHA_PLACEABLE, annotated, 1 - ALPHA_PLACEABLE, 0)
            # Draw green contour border
            cv2.drawContours(annotated, contours, -1, CLR_PLACEABLE, 2, cv2.LINE_AA)
            # Label only the largest zone
            if idx == 0:
                _draw_label_safe(annotated, box, CLR_PLACEABLE, "Furniture here", h, w, at_center=True)
        for box in block_boxes:
            _draw_box(annotated, box, CLR_BLOCKED, thickness=2)
            _draw_label_safe(annotated, box, CLR_BLOCKED, "Blocked zone", h, w, at_corner=True)

        annotated = _draw_legend(annotated)

        regions.floor            = floor_box
        regions.walls            = wall_boxes
        regions.windows          = window_boxes
        regions.doors            = door_boxes
        regions.placeable_spaces = place_boxes
        regions.blocked_zones    = block_boxes
        regions.floor_mask       = floor_mask
        regions.placeable_masks  = place_masks

        logger.info(
            "Room analysis: floor=%s walls=%d windows=%d doors=%d placeable=%d blocked=%d",
            "yes" if floor_box else "no",
            len(wall_boxes), len(window_boxes), len(door_boxes), len(place_boxes), len(block_boxes),
        )
        return annotated, regions

    # ══════════════════════════════════════════════════════════════════
    #  1. FLOOR — homogeneous region in bottom half
    # ══════════════════════════════════════════════════════════════════
    def _detect_floor(self, image, h, w):
        # Floor must be a bottom-connected surface. Use the bottom strip as
        # the colour seed, then keep only lower-image components touching bottom.
        # A valid floor must be bottom-connected. Keep the search in the lower
        # half so bright walls/ceilings cannot become the floor overlay.
        floor_min_y = int(h * 0.55)
        search_top = floor_min_y
        roi = image[search_top:, :]

        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        roi_lab = lab[search_top:, :].astype(np.float32)
        seed = lab[int(h * 0.88):h, int(w * 0.15):int(w * 0.85)].astype(np.float32)
        seed_mean = seed.reshape(-1, 3).mean(axis=0)
        seed_std = float(seed.reshape(-1, 3).std())
        colour_dist = np.linalg.norm(roi_lab - seed_mean, axis=2)

        L = roi_lab[:, :, 0]
        blur = cv2.GaussianBlur(L, (25, 25), 0)
        homogeneous = np.abs(L - blur) < 30
        similar_colour = colour_dist < max(34, min(62, 28 + seed_std * 0.35))
        floor_candidate = np.logical_and(homogeneous, similar_colour).astype(np.uint8) * 255

        k = cv2.getStructuringElement(cv2.MORPH_RECT, (31, 21))
        floor_candidate = cv2.morphologyEx(floor_candidate, cv2.MORPH_CLOSE, k)
        floor_candidate = cv2.morphologyEx(floor_candidate, cv2.MORPH_OPEN,  k)

        n, labels, stats, _ = cv2.connectedComponentsWithStats(floor_candidate, connectivity=8)
        best_lbl, best_area = -1, 0
        for lbl in range(1, n):
            a = stats[lbl, cv2.CC_STAT_AREA]
            y = stats[lbl, cv2.CC_STAT_TOP] + search_top
            bh = stats[lbl, cv2.CC_STAT_HEIGHT]
            bw = stats[lbl, cv2.CC_STAT_WIDTH]
            touches_bottom = (y + bh) >= int(h * 0.96)
            wide_enough = bw >= int(w * 0.18)
            if touches_bottom and wide_enough and a > best_area:
                best_area, best_lbl = a, lbl

        # If no confident component is found, keep the floor conservative and low.
        if best_lbl == -1 or best_area < h * w * 0.05:
            fallback_y = int(h * 0.62)
            mask = np.zeros((h, w), dtype=np.uint8)
            mask[fallback_y:, :] = 255
            return mask, RegionBox(0, fallback_y, w, h - fallback_y)

        roi_mask = (labels == best_lbl).astype(np.uint8) * 255
        full     = np.zeros((h, w), dtype=np.uint8)
        full[search_top:, :] = roi_mask

        x  = int(stats[best_lbl, cv2.CC_STAT_LEFT])
        y  = max(int(stats[best_lbl, cv2.CC_STAT_TOP]) + search_top, floor_min_y)
        bw = int(stats[best_lbl, cv2.CC_STAT_WIDTH])
        full[:y, :] = 0
        
        # Ensure the mask is filled down to the bottom for any columns that are part of the floor
        for col in range(x, x + bw):
            col_pixels = full[y:h, col]
            if np.any(col_pixels > 0):
                first_idx = np.argmax(col_pixels > 0) + y
                full[first_idx:h, col] = 255

        ys, xs = np.where(full > 0)
        if len(xs) == 0:
            fallback_y = int(h * 0.62)
            full[fallback_y:, :] = 255
            return full, RegionBox(0, fallback_y, w, h - fallback_y)

        x0, x1 = int(xs.min()), int(xs.max())
        y0 = max(int(ys.min()), floor_min_y)
        return full, RegionBox(x0, y0, x1 - x0 + 1, h - y0)

    # ══════════════════════════════════════════════════════════════════
    #  2. WALLS — STRICT: large low-texture planes ABOVE the floor
    #
    #  Accept only regions that:
    #    - Sit fully above the floor line
    #    - Cover meaningful area (≥ 5% of image)
    #    - Are wide enough and stay above the floor
    #    - Have mostly low edge density (plain wall, not clutter)
    #  Prefer miss over inventing a full-frame wall.
    # ══════════════════════════════════════════════════════════════════
    def _detect_walls(self, image, h, w, floor_box=None):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 40, 110)
        wall_bottom = min(
            floor_box.y if floor_box else int(h * 0.62),
            int(h * 0.68),
        )

        # Soften edges so hanging coats / frames don't shatter wall planes
        edge_dil = cv2.dilate(edges, cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (3, 3)), iterations=1)
        inv = cv2.bitwise_not(edge_dil)
        k = cv2.getStructuringElement(cv2.MORPH_RECT, (31, 21))
        inv = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, k)
        inv = cv2.morphologyEx(inv, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (15, 15)))
        inv[wall_bottom:, :] = 0
        inv[: max(int(h * 0.02), 4), :] = 0

        n, labels, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
        candidates = []

        for lbl in range(1, n):
            area = int(stats[lbl, cv2.CC_STAT_AREA])
            if area < h * w * 0.05:
                continue
            x = int(stats[lbl, cv2.CC_STAT_LEFT])
            y = int(stats[lbl, cv2.CC_STAT_TOP])
            bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
            bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])

            if bw < w * 0.14 or bh < h * 0.10:
                continue
            if y + bh > wall_bottom + int(h * 0.02):
                continue
            # Tall thin strip → door / wardrobe, not a wall plane
            if bh / max(bw, 1) > 3.2 and bw < w * 0.22:
                continue

            mask = (labels == lbl).astype(np.uint8) * 255
            ys, xs = np.where(mask > 0)
            if len(xs) == 0:
                continue

            edge_density = float(edges[mask > 0].mean()) / 255.0
            if edge_density > 0.18:
                continue

            roi = image[mask > 0]
            if roi.size == 0:
                continue
            color_std = float(roi.std())
            if color_std > 58:
                continue

            gray_roi = gray[mask > 0]
            if float(gray_roi.std()) > 48:
                continue

            cy = float(ys.mean())
            if cy > wall_bottom * 0.95:
                continue

            score = (
                (area / (h * w)) * 8
                + (bw / w) * 4
                + max(0, 0.18 - edge_density) * 18
                + max(0, 58 - color_std) / 12
            )
            candidates.append((mask, RegionBox(x, y, bw, bh), score))

        candidates.sort(key=lambda c: c[2], reverse=True)
        filtered = self._nms_regions(candidates, iou_threshold=0.40)[:2]

        # Fallback: left / right wall bands if ≥ 55% of pixels are low-edge
        if not filtered:
            band_top = int(h * 0.06)
            band_bot = wall_bottom
            band_h = band_bot - band_top
            if band_h > h * 0.15:
                for x0, x1, side in (
                    (0, int(w * 0.42), "left"),
                    (int(w * 0.58), w, "right"),
                    (int(w * 0.15), int(w * 0.85), "center"),
                ):
                    region_edges = edges[band_top:band_bot, x0:x1]
                    region_gray = gray[band_top:band_bot, x0:x1]
                    if region_edges.size == 0:
                        continue
                    edge_density = float(region_edges.mean()) / 255.0
                    lum_std = float(region_gray.std())
                    # Center band is stricter (avoid marking whole room as wall)
                    max_edge = 0.11 if side == "center" else 0.16
                    max_std = 34 if side == "center" else 42
                    if edge_density <= max_edge and lum_std <= max_std:
                        mask = np.zeros((h, w), dtype=np.uint8)
                        mask[band_top:band_bot, x0:x1] = 255
                        bw = x1 - x0
                        score = (1.0 - edge_density) * 10 + (bw / w) * 3
                        candidates.append(
                            (mask, RegionBox(x0, band_top, bw, band_h), score)
                        )
                candidates.sort(key=lambda c: c[2], reverse=True)
                filtered = self._nms_regions(candidates, iou_threshold=0.35)[:2]

        if not filtered:
            return [], []
        m, b = zip(*filtered)
        return list(m), list(b)

    # ══════════════════════════════════════════════════════════════════
    #  3. WINDOWS — STRICT bright framed openings
    #
    #  Must pass ALL of:
    #    - Upper / mid wall position (center_y ≤ 50% height)
    #    - Contained (does not touch ≥2 image borders)
    #    - Size: 1%–15% of image area; width ≤ 40%; height ≤ 42%
    #    - Aspect 0.45–3.2 (typical window panes)
    #    - High rectangularity
    #    - Bright vs local wall neighbourhood (contrast ≥ 25)
    #    - Low colour variance (not curtains / posters)
    #    - Bottom does NOT reach the floor band
    #  Loose edge-only fallback removed — prefer empty over false window.
    # ══════════════════════════════════════════════════════════════════
    def _detect_windows(self, image, h, w):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        floor_cut = int(h * 0.72)

        otsu_thresh, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        # Require high absolute brightness — windows are light sources / sky
        thresholds = sorted({
            max(int(otsu_thresh * 1.10), 175),
            max(int(otsu_thresh * 1.25), 200),
            210,
        })

        all_candidates = []

        for thresh_val in thresholds:
            _, bright = cv2.threshold(gray, thresh_val, 255, cv2.THRESH_BINARY)
            bright[floor_cut:, :] = 0

            k = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
            bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, k)
            bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, k)

            contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < h * w * 0.010 or area > h * w * 0.15:
                    continue

                x, y, bw, bh = cv2.boundingRect(cnt)
                aspect = bw / max(bh, 1)
                if not (0.45 < aspect < 3.2):
                    continue
                if bw > w * 0.40 or bh > h * 0.42:
                    continue
                if bw < w * 0.04 or bh < h * 0.04:
                    continue

                # Contained in wall — not an image-border light leak
                edges_touched = sum([
                    x <= 3,
                    y <= 3,
                    (x + bw) >= w - 3,
                    (y + bh) >= h - 3,
                ])
                if edges_touched >= 2:
                    continue

                center_y = y + bh / 2.0
                if center_y > h * 0.50:
                    continue
                # Must not reach floor band
                if (y + bh) > int(h * 0.68):
                    continue

                rect_area = bw * bh
                rectangularity = area / rect_area if rect_area else 0
                if rectangularity < 0.55:
                    continue

                roi_gray = gray[y:y + bh, x:x + bw]
                if roi_gray.size == 0:
                    continue
                region_mean = float(roi_gray.mean())
                if region_mean < 170:
                    continue

                roi_bgr = image[y:y + bh, x:x + bw]
                color_std = float(roi_bgr.std())
                if color_std > 55:
                    continue  # curtains / patterned fabric / posters

                # Local wall contrast: window must be brighter than surroundings
                pad = max(8, min(bw, bh) // 4)
                x0 = max(0, x - pad)
                y0 = max(0, y - pad)
                x1 = min(w, x + bw + pad)
                y1 = min(h, y + bh + pad)
                surround = gray[y0:y1, x0:x1].copy()
                # Punch out the candidate interior
                sy0, sy1 = y - y0, y - y0 + bh
                sx0, sx1 = x - x0, x - x0 + bw
                surround[sy0:sy1, sx0:sx1] = 0
                ring = surround[surround > 0]
                if ring.size < 20:
                    continue
                contrast = region_mean - float(ring.mean())
                if contrast < 25:
                    continue

                # Optional frame hint: border edges ≥ interior edges
                edges = cv2.Canny(gray, 60, 150)
                border = np.zeros_like(roi_gray, dtype=np.uint8)
                border[:3, :] = 1
                border[-3:, :] = 1
                border[:, :3] = 1
                border[:, -3:] = 1
                interior = 1 - border
                e_roi = edges[y:y + bh, x:x + bw]
                border_e = float(e_roi[border > 0].mean()) if border.any() else 0
                interior_e = float(e_roi[interior > 0].mean()) if interior.any() else 0
                frame_bonus = 1.5 if border_e > interior_e * 1.15 else 0.0

                score = (
                    rectangularity * 6
                    + min(region_mean / 40.0, 5)
                    + min(contrast / 15.0, 4)
                    + max(0, 55 - color_std) / 12
                    + (1.0 - center_y / h) * 2
                    + frame_bonus
                )

                mask = np.zeros((h, w), dtype=np.uint8)
                cv2.drawContours(mask, [cnt], -1, 255, -1)
                all_candidates.append((mask, RegionBox(x, y, bw, bh), score))

        all_candidates.sort(key=lambda c: c[2], reverse=True)
        filtered = self._nms_regions(all_candidates, iou_threshold=0.30)[:2]
        if filtered:
            m, b = zip(*filtered)
            return list(m), list(b)
        return [], []

    # ══════════════════════════════════════════════════════════════════
    #  4. PLACEABLE SPACES — open floor areas, object-aware
    #
    #  Key improvement: uses GrabCut-inspired foreground mask to detect
    #  where a person/large object is sitting on the floor, then
    #  excludes those cells from placeable zones.
    # ══════════════════════════════════════════════════════════════════
    def _detect_placeable(self, image, h, w, floor_mask, blocked_boxes,
                          object_boxes=None, object_polygons=None):
        if floor_mask is None:
            return [], []

        object_boxes = object_boxes or []
        gray  = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 40, 130)

        # ── Detect occupied regions (person / large objects) ──────────
        occupancy = self._occupancy_from_objects(h, w, object_polygons, object_boxes)
        if occupancy is None:
            # Nothing was detected, so fall back to guessing from the photo.
            occupancy = self._build_occupancy_mask(image, h, w, edges)
        blocked_mask = np.zeros((h, w), dtype=np.uint8)
        for box in blocked_boxes:
            x0 = max(box.x, 0)
            y0 = max(box.y, 0)
            x1 = min(box.x + box.w, w)
            y1 = min(box.y + box.h, h)
            blocked_mask[y0:y1, x0:x1] = 255

        # Always carve detected objects out of placeable space — even small
        # ones that failed the blocked-zone minimum-area filter. Outlines are
        # used where YOLO produced them; a box is the fallback.
        footprints = self._occupancy_from_objects(h, w, object_polygons, object_boxes)
        if footprints is not None:
            blocked_mask[footprints > 0] = 255

        # ── Sliding window over floor area ────────────────────────────
        cell_h = max(h // 16, 12)
        cell_w = max(w // 16, 12)

        open_mask = np.zeros((h, w), dtype=np.uint8)
        EDGE_THRESHOLD    = 0.15
        OCCUPANCY_THRESHOLD = 0.35

        for y0 in range(0, h, cell_h // 2):
            for x0 in range(0, w, cell_w // 2):
                y1 = min(y0 + cell_h, h)
                x1 = min(x0 + cell_w, w)

                # Must be on the floor
                if floor_mask[y0:y1, x0:x1].mean() < 80:
                    continue

                # Must not overlap a blocked area such as a door, window path,
                # or an already detected object.
                if blocked_mask[y0:y1, x0:x1].mean() > 10:
                    continue

                # Must have low edge density
                if edges[y0:y1, x0:x1].mean() / 255.0 > EDGE_THRESHOLD:
                    continue

                # Must NOT be mostly occupied by a person/object
                if occupancy[y0:y1, x0:x1].mean() / 255.0 > OCCUPANCY_THRESHOLD:
                    continue

                open_mask[y0:y1, x0:x1] = 255

        open_mask = cv2.bitwise_and(open_mask, floor_mask)
        open_mask[blocked_mask > 0] = 0

        # Morphological cleanup — merge nearby open patches
        k_merge = cv2.getStructuringElement(cv2.MORPH_RECT, (cell_w * 2, cell_h * 2))
        k_clean = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (10, 10))
        open_mask = cv2.morphologyEx(open_mask, cv2.MORPH_CLOSE, k_merge)
        open_mask = cv2.morphologyEx(open_mask, cv2.MORPH_OPEN,  k_clean)

        n, labels, stats, _ = cv2.connectedComponentsWithStats(open_mask, connectivity=8)

        # Minimum zone: 2% of image
        # A real but small patch of clear floor beats the fallback below,
        # which returns bare floor minus the boxes YOLO could name. COCO has
        # no class for a coffee table, an ottoman or a rug, so that fallback
        # calls a living room's busiest floor its most placeable: measured on
        # one photo, the strict mask here had an edge density of 0.070 while
        # the fallback's was 0.245, against 0.132 for the whole image.
        #
        # 2% of the frame discarded strict results routinely — a furnished
        # room rarely has that much clear floor in view, and perspective
        # shrinks whatever is far away. The metre-based minimum in
        # cv.free_space is the meaningful gate; this one only rejects noise.
        min_zone_area = int(h * w * 0.004)

        masks, boxes = [], []
        for lbl in range(1, n):
            area = stats[lbl, cv2.CC_STAT_AREA]
            if area < min_zone_area:
                continue
            x  = int(stats[lbl, cv2.CC_STAT_LEFT])
            y  = int(stats[lbl, cv2.CC_STAT_TOP])
            bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
            bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
            masks.append((labels == lbl).astype(np.uint8) * 255)
            boxes.append(RegionBox(x, y, bw, bh))

        combined = sorted(zip(masks, boxes), key=lambda mb: mb[1].area, reverse=True)
        
        # If no placeable space is detected but we have a floor, choose the
        # largest remaining open floor component after blocked zones are removed.
        if not combined:
            fallback_open = floor_mask.copy()
            fallback_open[blocked_mask > 0] = 0
            k_safe = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (15, 15))
            fallback_open = cv2.morphologyEx(fallback_open, cv2.MORPH_OPEN, k_safe)
            n2, labels2, stats2, _ = cv2.connectedComponentsWithStats(fallback_open, connectivity=8)
            best_lbl, best_area = -1, 0
            for lbl in range(1, n2):
                area = stats2[lbl, cv2.CC_STAT_AREA]
                if area > best_area:
                    best_lbl, best_area = lbl, area
            if best_lbl != -1 and best_area >= int(h * w * 0.01):
                mask = (labels2 == best_lbl).astype(np.uint8) * 255
                x = int(stats2[best_lbl, cv2.CC_STAT_LEFT])
                y = int(stats2[best_lbl, cv2.CC_STAT_TOP])
                bw = int(stats2[best_lbl, cv2.CC_STAT_WIDTH])
                bh = int(stats2[best_lbl, cv2.CC_STAT_HEIGHT])
                masks.append(mask)
                boxes.append(RegionBox(x, y, bw, bh))
        else:
            m, b = zip(*combined)
            masks = list(m)[:4]
            boxes = list(b)[:4]

        return masks, boxes

    def _occupancy_from_objects(self, h, w, polygons, boxes):
        """Occupied floor, taken from what was actually detected.

        This replaces a guess that could not work. The previous mask called a
        pixel occupied when it was darker than the 85th percentile of
        luminance or lay near any edge — so in a room with bright walls and a
        dark wood floor, the floor itself came back as furniture. Measured on
        one photo it claimed 89.2% of the frame, leaving 14 of 1056 candidate
        cells and forcing the fallback path every time.

        Segmentation outlines say where objects are instead of inferring it
        from brightness. They are also tighter than bounding boxes: the floor
        at the corners of a box around an armchair is free floor, and used to
        be discarded.

        Returns None when nothing was detected, so the caller can decide
        whether guessing is better than assuming an empty room.
        """
        drawn = 0
        mask = np.zeros((h, w), dtype=np.uint8)
        for polygon in polygons or ():
            if polygon is None or len(polygon) < 3:
                continue
            cv2.fillPoly(mask, [np.array(polygon, dtype=np.int32)], 255)
            drawn += 1
        if drawn == 0:
            # No outlines available — box footprints are coarse but honest.
            for box in boxes or ():
                x0, y0 = max(box.x, 0), max(box.y, 0)
                x1, y1 = min(box.x + box.w, w), min(box.y + box.h, h)
                if x1 > x0 and y1 > y0:
                    mask[y0:y1, x0:x1] = 255
                    drawn += 1
        if drawn == 0:
            return None
        return mask

    def _build_occupancy_mask(self, image, h, w, edges):
        """
        Builds a mask indicating where large foreground objects (people,
        furniture) are present. Uses color-based skin/dark-region detection
        combined with edge clustering.
        """
        # Method: detect regions that are darker than the background
        # (people wearing dark clothes, furniture) using LAB luminance
        lab = cv2.cvtColor(image, cv2.COLOR_BGR2LAB)
        L   = lab[:, :, 0].astype(np.float32)

        # Background luminance estimate = upper percentile of the image
        bg_luminance = np.percentile(L, 85)

        # Foreground: significantly darker than background
        foreground = (L < bg_luminance * 0.75).astype(np.uint8) * 255

        # Also include high-edge-density regions (furniture legs, objects)
        edge_dense = (edges > 0).astype(np.uint8) * 255

        # Combine
        combined = cv2.bitwise_or(foreground, edge_dense)

        # Dilate to fill gaps
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        combined = cv2.dilate(combined, k, iterations=1)

        return combined

    # ══════════════════════════════════════════════════════════════════
    #  5. DOORS — STRICT tall openings that meet the floor
    #
    #  Must pass ALL of:
    #    - Tall aspect (1.7–4.2 height/width)
    #    - Width 6%–22% of image; height 20%–70% of image
    #    - Bottom connects to floor (± 6% height)
    #    - Not a bright window (mean brightness / contrast rules)
    #    - Vertical frame edges stronger than door interior
    #    - Contrast vs wall above the lintel
    #  Broad HSV colour search removed (too many furniture false positives).
    #  Loose rectangle fallback removed — prefer empty over false door.
    # ══════════════════════════════════════════════════════════════════
    def _detect_doors(self, image, h, w, wall_boxes, floor_box=None):
        floor_y = floor_box.y if floor_box else int(h * 0.65)
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gray_blur = cv2.GaussianBlur(gray, (5, 5), 0)
        sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
        abs_sx = np.uint8(np.clip(np.abs(sobel_x), 0, 255))

        candidates = []

        def _validate_door(x, y, dw, dh, score_base=0):
            aspect_h = dh / max(dw, 1)
            if not (1.7 < aspect_h < 4.2):
                return None
            if dh < h * 0.20 or dh > h * 0.70:
                return None
            if dw < w * 0.06 or dw > w * 0.22:
                return None
            # Door head should not sit at absolute image top (ceiling)
            if y < h * 0.04:
                return None

            bottom = y + dh
            # Must meet the floor band
            if abs(bottom - floor_y) > h * 0.06 and bottom < floor_y - h * 0.02:
                return None
            if bottom < floor_y - h * 0.08:
                return None
            if bottom > min(h - 1, floor_y + int(h * 0.12)):
                return None

            # Reject image-border strips
            margin = max(int(w * 0.015), 4)
            if x <= margin and dw < w * 0.12:
                return None
            if (x + dw) >= (w - margin) and dw < w * 0.12:
                return None
            if x <= margin and (x + dw) >= (w - margin):
                return None

            region = gray[y:y + dh, x:x + dw]
            if region.size == 0:
                return None
            reg_mean = float(region.mean())
            reg_std = float(region.std())

            # Bright + flat → window, not door
            if reg_mean > 185 and reg_std < 22:
                return None
            if reg_mean > 210:
                return None

            # Wall-above contrast
            lintel_h = max(int(dh * 0.08), 8)
            wall_y0 = max(0, y - lintel_h)
            contrast = 0.0
            if y - wall_y0 >= 4:
                wall_above = float(gray[wall_y0:y, x:x + dw].mean())
                contrast = abs(reg_mean - wall_above)
                if contrast < 8:
                    return None

            # Vertical frames stronger than interior
            frame_w = max(dw // 7, 3)
            lx0 = max(0, x)
            lx1 = min(w, x + frame_w)
            rx0 = max(0, x + dw - frame_w)
            rx1 = min(w, x + dw)
            left_strip = float(abs_sx[y:y + dh, lx0:lx1].mean()) if lx1 > lx0 else 0
            right_strip = float(abs_sx[y:y + dh, rx0:rx1].mean()) if rx1 > rx0 else 0
            cx0 = x + dw // 3
            cx1 = x + 2 * dw // 3
            interior = float(abs_sx[y:y + dh, cx0:cx1].mean()) if cx1 > cx0 else 0
            frame_strength = max(left_strip, right_strip)
            if frame_strength < 8:
                return None
            if frame_strength < interior * 1.05 and min(left_strip, right_strip) < interior:
                return None

            # Uniform-ish panel (closed door) OR darker opening
            if reg_std > 55 and reg_mean > 110:
                return None  # busy furniture texture

            score = (
                score_base
                + min(aspect_h, 3.5) / 3.5 * 4
                + (bottom / h) * 3
                + min(contrast, 60) / 12
                + min(frame_strength, 50) / 18
                + (dh / h) * 3
                + (2 if reg_mean < 100 else 0)  # open doorway bonus
            )
            mask = np.zeros((h, w), dtype=np.uint8)
            cv2.rectangle(mask, (x, y), (x + dw, y + dh), 255, -1)
            return (mask, RegionBox(x, y, dw, dh), score)

        # ── Strategy A: Vertical frame-pair detection ──────────────
        wall_zone = abs_sx[:floor_y, :]
        col_strength = wall_zone.sum(axis=0).astype(np.float64)
        if col_strength.max() > 0:
            avg_col = float(col_strength.mean())
            strong_cols = np.where(col_strength > avg_col * 2.8)[0]
            if len(strong_cols) > 0:
                groups = []
                start = prev = int(strong_cols[0])
                for c in strong_cols[1:]:
                    c = int(c)
                    if c - prev > 4:
                        groups.append((start, prev))
                        start = c
                    prev = c
                groups.append((start, prev))

                min_door_w = int(w * 0.06)
                max_door_w = int(w * 0.22)
                for i, (lx0, lx1) in enumerate(groups):
                    left_x = (lx0 + lx1) // 2
                    for j, (rx0, rx1) in enumerate(groups):
                        if j <= i:
                            continue
                        right_x = (rx0 + rx1) // 2
                        door_w = right_x - left_x
                        if door_w < min_door_w or door_w > max_door_w:
                            continue
                        for door_h_pct in (0.55, 0.45, 0.35):
                            door_h = int(h * door_h_pct)
                            if door_h < h * 0.20:
                                continue
                            door_y = floor_y - door_h
                            if door_y < int(h * 0.04):
                                continue
                            region = gray_blur[door_y:floor_y, left_x:right_x]
                            if region.size == 0:
                                continue
                            if float(region.std()) > 42:
                                continue
                            result = _validate_door(left_x, door_y, door_w, door_h, score_base=3)
                            if result:
                                candidates.append(result)

        # ── Strategy B: Dark open doorway ──────────────────────────
        adaptive = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV, 51, 5,
        )
        k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (9, 18))
        adaptive = cv2.morphologyEx(adaptive, cv2.MORPH_CLOSE, k_close)
        k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (7, 7))
        adaptive = cv2.morphologyEx(adaptive, cv2.MORPH_OPEN, k_open)

        contours, _ = cv2.findContours(adaptive, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < h * w * 0.012 or area > h * w * 0.18:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            if (y + bh) < floor_y - h * 0.06:
                continue
            aspect_h = bh / max(bw, 1)
            if not (1.7 < aspect_h < 4.2):
                continue
            if bw > w * 0.22 or bw < w * 0.06:
                continue
            region_mean = float(gray[y:y + bh, x:x + bw].mean())
            if region_mean > 95:
                continue  # open doorway must be dark
            rect_area = bw * bh
            rectangularity = area / rect_area if rect_area else 0
            if rectangularity < 0.45:
                continue
            result = _validate_door(x, y, bw, bh, score_base=4)
            if result:
                candidates.append(result)

        # ── Strategy C: closed wood-tone panels (NARROW range only) ─
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)
        # Tight wood range only — avoids matching grey walls / furniture
        wood = cv2.inRange(hsv, np.array([8, 40, 40]), np.array([28, 200, 190]))
        k_c = cv2.getStructuringElement(cv2.MORPH_RECT, (10, 18))
        wood = cv2.morphologyEx(wood, cv2.MORPH_CLOSE, k_c)
        wood = cv2.morphologyEx(wood, cv2.MORPH_OPEN, cv2.getStructuringElement(cv2.MORPH_RECT, (5, 5)))
        contours, _ = cv2.findContours(wood, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < h * w * 0.015 or area > h * w * 0.14:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            result = _validate_door(x, y, bw, bh, score_base=1)
            if result:
                candidates.append(result)

        filtered = self._nms_regions(candidates, iou_threshold=0.35)[:2]
        if filtered:
            m, b = zip(*filtered)
            return list(m), list(b)
        return [], []

    def _nms_regions(self, candidates, iou_threshold=0.30):
        """Non-maximum suppression for region candidates.
        candidates: list of (mask, RegionBox, score), sorted by score descending.
        Returns list of (mask, RegionBox) with overlapping ones removed.
        """
        if not candidates:
            return []

        # Ensure highest score first
        candidates = sorted(candidates, key=lambda c: c[2], reverse=True)

        kept = []
        for mask, box, score in candidates:
            overlap = False
            for _, kept_box in kept:
                x1 = max(box.x, kept_box.x)
                y1 = max(box.y, kept_box.y)
                x2 = min(box.x + box.w, kept_box.x + kept_box.w)
                y2 = min(box.y + box.h, kept_box.y + kept_box.h)
                if x2 > x1 and y2 > y1:
                    inter = (x2 - x1) * (y2 - y1)
                    a1 = box.w * box.h
                    a2 = kept_box.w * kept_box.h
                    union = a1 + a2 - inter
                    if union > 0 and inter / union > iou_threshold:
                        overlap = True
                        break
            if not overlap:
                kept.append((mask, box))
        return kept

    def _box_iou(self, a: RegionBox, b: RegionBox) -> float:
        x1 = max(a.x, b.x)
        y1 = max(a.y, b.y)
        x2 = min(a.x + a.w, b.x + b.w)
        y2 = min(a.y + a.h, b.y + b.h)
        if x2 <= x1 or y2 <= y1:
            return 0.0
        inter = (x2 - x1) * (y2 - y1)
        union = a.w * a.h + b.w * b.h - inter
        return inter / union if union > 0 else 0.0

    def _subtract_overlaps(self, masks, boxes, others, iou_limit=0.35):
        """Drop wall regions that heavily overlap doors/windows."""
        if not boxes or not others:
            return masks, boxes
        kept_m, kept_b = [], []
        for mask, box in zip(masks, boxes):
            if any(self._box_iou(box, other) >= iou_limit for other in others):
                continue
            kept_m.append(mask)
            kept_b.append(box)
        return kept_m, kept_b

    # ══════════════════════════════════════════════════════════════════
    #  6. BLOCKED ZONES — windows, doors, and occupied object footprints
    # ══════════════════════════════════════════════════════════════════
    def _detect_blocked(self, h, w, window_boxes, door_boxes, object_boxes, floor_box):
        candidates = []
        floor_y = floor_box.y if floor_box else int(h * 0.72)

        def add_box(x, y, bw, bh):
            x0 = max(int(x), 0)
            y0 = max(int(y), 0)
            x1 = min(int(x + bw), w)
            y1 = min(int(y + bh), h)
            if x1 <= x0 or y1 <= y0:
                return
            if (x1 - x0) * (y1 - y0) < h * w * 0.015:
                return
            mask = np.zeros((h, w), dtype=np.uint8)
            mask[y0:y1, x0:x1] = 255
            candidates.append((mask, RegionBox(x0, y0, x1 - x0, y1 - y0), 1))

        for wb in window_boxes:
            # Only mark blocked zone directly below the window on the floor
            y_top = max(wb.y + wb.h, floor_y)
            y_bot = min(y_top + int(h * 0.12), h)  # small strip below window
            x_lo  = max(wb.x, 0)
            x_hi  = min(wb.x + wb.w, w)
            add_box(x_lo, y_top, x_hi - x_lo, y_bot - y_top)

        for db in door_boxes:
            pad_x = int(db.w * 0.20)
            x_lo = db.x - pad_x
            x_hi = db.x + db.w + pad_x
            y_top = max(floor_y, db.y + int(db.h * 0.75))
            add_box(x_lo, y_top, x_hi - x_lo, h - y_top)

        for ob in object_boxes:
            # Mark object footprints that touch the floor band.
            # Use a lower area floor than windows/doors so chairs/plants count.
            obj_bottom = ob.y + ob.h
            if obj_bottom < floor_y - int(h * 0.05):
                continue  # object is entirely above the floor, skip
            y_top = max(ob.y, floor_y - int(h * 0.02))
            y_bot = min(obj_bottom + int(h * 0.02), h)
            if y_bot <= y_top:
                continue
            x0 = max(int(ob.x), 0)
            y0 = max(int(y_top), 0)
            x1 = min(int(ob.x + ob.w), w)
            y1 = min(int(y_bot), h)
            if x1 <= x0 or y1 <= y0:
                continue
            if (x1 - x0) * (y1 - y0) < h * w * 0.004:
                continue
            mask = np.zeros((h, w), dtype=np.uint8)
            mask[y0:y1, x0:x1] = 255
            candidates.append((mask, RegionBox(x0, y0, x1 - x0, y1 - y0), 1))

        filtered = self._nms_regions(candidates, iou_threshold=0.45)
        if filtered:
            m, b = zip(*filtered[:4])
            return list(m), list(b)
        return [], []


# ══════════════════════════════════════════════════════════════════════
#  Drawing utilities
# ══════════════════════════════════════════════════════════════════════

def _paint_mask(image, mask, colour, alpha):
    overlay  = image.copy()
    coloured = np.full_like(image, colour, dtype=np.uint8)
    overlay[mask > 0] = cv2.addWeighted(image, 1 - alpha, coloured, alpha, 0)[mask > 0]
    return overlay


def _draw_box(image, box: RegionBox, colour: tuple, thickness: int = 2):
    cv2.rectangle(
        image,
        (box.x, box.y),
        (box.x + box.w, box.y + box.h),
        colour, thickness, cv2.LINE_AA,
    )


def _draw_label_safe(
    image,
    box: RegionBox,
    colour: tuple,
    label: str,
    img_h: int,
    img_w: int,
    at_corner: bool = False,
    at_center: bool = False,
):
    """Draw label, guaranteed to stay within image bounds."""
    scale = max(img_w / 1800, 0.44)
    (tw, th), baseline = cv2.getTextSize(label, FONT, scale, LABEL_THICKNESS)

    if at_center:
        cx, cy = box.center
        lx = cx - tw // 2
        ly = cy + th // 2
    else:
        # Top-left corner of box
        lx = box.x
        ly = box.y - LABEL_PAD - 2
        if ly - th - LABEL_PAD < 0:
            # Flip below the box top edge if no room above
            ly = box.y + th + LABEL_PAD + 4

    # Hard-clamp inside image
    lx = max(LABEL_PAD, min(lx, img_w - tw - LABEL_PAD * 2 - 4))
    ly = max(th + LABEL_PAD + 2, min(ly, img_h - baseline - LABEL_PAD))

    # Background pill
    cv2.rectangle(
        image,
        (lx - LABEL_PAD, ly - th - LABEL_PAD),
        (lx + tw + LABEL_PAD, ly + baseline + 2),
        (20, 20, 20), -1,
    )
    # Colour accent bar
    cv2.rectangle(
        image,
        (lx - LABEL_PAD,     ly - th - LABEL_PAD),
        (lx - LABEL_PAD + 4, ly + baseline + 2),
        colour, -1,
    )
    cv2.putText(image, label, (lx, ly), FONT, scale,
                (255, 255, 255), LABEL_THICKNESS, cv2.LINE_AA)


def _draw_legend(image: np.ndarray) -> np.ndarray:
    h, w = image.shape[:2]
    entries = [
        ("Floor",           CLR_FLOOR),
        ("Wall",            CLR_WALL),
        ("Window (avoid)",  CLR_WINDOW),
        ("Door",            CLR_DOOR),
        ("Furniture here",  CLR_PLACEABLE),
        ("Blocked zone",    CLR_BLOCKED),
    ]

    scale = max(w / 2200, 0.42)
    lh    = 26
    pad   = 10
    box_w = 210
    box_h = pad * 2 + len(entries) * lh + lh
    bx    = w - box_w - pad
    by    = pad

    overlay = image.copy()
    cv2.rectangle(overlay, (bx, by), (bx + box_w, by + box_h), (15, 15, 15), -1)
    cv2.addWeighted(overlay, 0.72, image, 0.28, 0, image)

    cv2.putText(image, "ROOM ANALYSIS", (bx + pad, by + lh),
                FONT, scale * 0.9, (220, 220, 220), 1, cv2.LINE_AA)

    for i, (lbl, col) in enumerate(entries):
        tx = bx + pad
        ty = by + lh + (i + 1) * lh + 4
        cv2.circle(image, (tx + 6, ty - 6), 6, col, -1, cv2.LINE_AA)
        cv2.putText(image, lbl, (tx + 17, ty),
                    FONT, scale, (210, 210, 210), 1, cv2.LINE_AA)

    return image
