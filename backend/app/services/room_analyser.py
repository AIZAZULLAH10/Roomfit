"""
Room Analyser — v3
──────────────────
Detects and visually marks:
  1. FLOOR           — ground surface (where furniture sits)
  2. WALLS           — vertical boundary surfaces
  3. WINDOWS         — genuine bright rectangular openings
  4. PLACEABLE SPACE — open floor area suitable for furniture
  5. BLOCKED ZONE    — in front of windows (avoid furniture here)

v3 improvements:
  - Adaptive brightness threshold for window detection (Otsu-based)
    so overexposed / very bright images don't false-trigger
  - Color variance check: curtains/wallpaper have high color variance,
    real windows have low variance (they are mostly uniform white/grey)
  - Placeable zones require meaningful open area — occupancy check
    using person/object silhouette via background subtraction heuristic
  - Wall label clamped inside image bounds (fixes "Wal" cutoff)
  - Minimum zone size raised to 5% of image
  - Label font scales with image resolution
"""

import logging
from dataclasses import dataclass, field

import cv2
import numpy as np

logger = logging.getLogger(__name__)

# ── Overlay colours (BGR) ──────────────────────────────────────────────────
CLR_FLOOR     = (188, 210, 230)
CLR_WALL      = (210, 180, 140)
CLR_WINDOW    = ( 30, 215, 255)
CLR_DOOR      = ( 80, 130, 230)   # warm orange
CLR_PLACEABLE = ( 60, 200,  60)
CLR_BLOCKED   = ( 60,  60, 220)

ALPHA_FLOOR     = 0.28
ALPHA_WALL      = 0.22
ALPHA_WINDOW    = 0.45
ALPHA_DOOR      = 0.35
ALPHA_PLACEABLE = 0.40
ALPHA_BLOCKED   = 0.38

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

    def analyse(self, image: np.ndarray) -> tuple[np.ndarray, RoomRegions]:
        h, w    = image.shape[:2]
        annotated = image.copy()
        regions   = RoomRegions()

        floor_mask, floor_box      = self._detect_floor(image, h, w)
        wall_masks, wall_boxes     = self._detect_walls(image, h, w)
        window_masks, window_boxes = self._detect_windows(image, h, w)
        door_masks, door_boxes     = self._detect_doors(image, h, w, wall_boxes)
        place_masks, place_boxes   = self._detect_placeable(image, h, w, floor_mask, window_boxes)
        block_masks, block_boxes   = self._detect_blocked(h, w, window_boxes)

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
            _draw_label_safe(annotated, box, CLR_DOOR, "Door", h, w, at_corner=True)
        for box in place_boxes:
            _draw_box(annotated, box, CLR_PLACEABLE, thickness=2)
            _draw_label_safe(annotated, box, CLR_PLACEABLE, "Furniture here", h, w, at_center=True)
        for box in block_boxes:
            _draw_box(annotated, box, CLR_BLOCKED, thickness=2)
            _draw_label_safe(annotated, box, CLR_BLOCKED, "Blocked", h, w, at_corner=True)

        annotated = _draw_legend(annotated)

        regions.floor            = floor_box
        regions.walls            = wall_boxes
        regions.windows          = window_boxes
        regions.doors            = door_boxes
        regions.placeable_spaces = place_boxes
        regions.blocked_zones    = block_boxes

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
        # Start searching from 50% of the height (covers more room angles)
        search_top = int(h * 0.50)
        roi = image[search_top:, :]

        lab  = cv2.cvtColor(roi, cv2.COLOR_BGR2LAB)
        L    = lab[:, :, 0].astype(np.float32)
        blur = cv2.GaussianBlur(L, (25, 25), 0)
        homo = (np.abs(L - blur) < 28).astype(np.uint8) * 255  # relaxed from 22

        k    = cv2.getStructuringElement(cv2.MORPH_RECT, (25, 25))
        homo = cv2.morphologyEx(homo, cv2.MORPH_CLOSE, k)
        homo = cv2.morphologyEx(homo, cv2.MORPH_OPEN,  k)

        n, labels, stats, _ = cv2.connectedComponentsWithStats(homo, connectivity=8)
        best_lbl, best_area = -1, 0
        for lbl in range(1, n):
            a = stats[lbl, cv2.CC_STAT_AREA]
            y = stats[lbl, cv2.CC_STAT_TOP] + search_top
            bh = stats[lbl, cv2.CC_STAT_HEIGHT]
            # The component MUST touch or be very close to the bottom of the image to be the floor
            if (y + bh) >= int(h * 0.95):
                if a > best_area:
                    best_area, best_lbl = a, lbl

        # If no valid floor component found, or it's too small (less than 5% of image area)
        if best_lbl == -1 or best_area < h * w * 0.05:
            # Fallback to the bottom 35% of the image
            fallback_y = int(h * 0.65)
            mask = np.zeros((h, w), dtype=np.uint8)
            mask[fallback_y:, :] = 255
            return mask, RegionBox(0, fallback_y, w, h - fallback_y)

        roi_mask = (labels == best_lbl).astype(np.uint8) * 255
        full     = np.zeros((h, w), dtype=np.uint8)
        full[search_top:, :] = roi_mask

        x  = int(stats[best_lbl, cv2.CC_STAT_LEFT])
        y  = int(stats[best_lbl, cv2.CC_STAT_TOP]) + search_top
        bw = int(stats[best_lbl, cv2.CC_STAT_WIDTH])
        bh = int(stats[best_lbl, cv2.CC_STAT_HEIGHT])
        
        # Ensure the mask is filled down to the bottom for any columns that are part of the floor
        for col in range(x, x + bw):
            col_pixels = full[y:h, col]
            if np.any(col_pixels > 0):
                first_idx = np.argmax(col_pixels > 0) + y
                full[first_idx:h, col] = 255

        return full, RegionBox(x, y, bw, h - y)

    # ══════════════════════════════════════════════════════════════════
    #  2. WALLS — large low-edge regions in upper 65%
    # ══════════════════════════════════════════════════════════════════
    def _detect_walls(self, image, h, w):
        gray  = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 30, 90)
        inv   = cv2.bitwise_not(edges)
        k     = cv2.getStructuringElement(cv2.MORPH_RECT, (20, 20))
        inv   = cv2.morphologyEx(inv, cv2.MORPH_CLOSE, k)
        inv[int(h * 0.65):, :] = 0

        n, labels, stats, _ = cv2.connectedComponentsWithStats(inv, connectivity=8)
        masks, boxes = [], []
        for lbl in range(1, n):
            area = stats[lbl, cv2.CC_STAT_AREA]
            if area < h * w * 0.04:
                continue
            x  = int(stats[lbl, cv2.CC_STAT_LEFT])
            y  = int(stats[lbl, cv2.CC_STAT_TOP])
            bw = int(stats[lbl, cv2.CC_STAT_WIDTH])
            bh = int(stats[lbl, cv2.CC_STAT_HEIGHT])
            if bw < w * 0.10:
                continue
            masks.append((labels == lbl).astype(np.uint8) * 255)
            boxes.append(RegionBox(x, y, bw, bh))

        combined = sorted(zip(masks, boxes), key=lambda mb: mb[1].area, reverse=True)[:2]
        if combined:
            m, b = zip(*combined)
            return list(m), list(b)
        return [], []

    # ══════════════════════════════════════════════════════════════════
    #  3. WINDOWS — multi-threshold + strict shape/position filters
    #
    #  Real windows are:
    #    - Contained within the wall (don't span entire image width)
    #    - Genuinely bright (gray mean > 150)
    #    - Rectangular with clear boundaries
    #    - Not touching all image edges (that would be a wall/ceiling)
    # ══════════════════════════════════════════════════════════════════
    def _detect_windows(self, image, h, w):
        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)

        # Use multiple thresholds to catch windows at different brightness levels
        otsu_thresh, _ = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
        thresholds = [
            max(int(otsu_thresh * 1.05), 160),
            max(int(otsu_thresh * 1.15), 190),
        ]

        all_candidates = []  # (mask, box, score)

        for thresh_val in thresholds:
            _, bright = cv2.threshold(gray, thresh_val, 255, cv2.THRESH_BINARY)
            bright[int(h * 0.85):, :] = 0

            k = cv2.getStructuringElement(cv2.MORPH_RECT, (8, 8))
            bright = cv2.morphologyEx(bright, cv2.MORPH_CLOSE, k)
            bright = cv2.morphologyEx(bright, cv2.MORPH_OPEN, k)

            contours, _ = cv2.findContours(bright, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)

            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < h * w * 0.005 or area > h * w * 0.30:
                    continue
                x, y, bw, bh = cv2.boundingRect(cnt)
                aspect = bw / max(bh, 1)
                if not (0.20 < aspect < 6.0):
                    continue

                # ── KEY: Reject regions that span too much of the image ──
                # Real windows don't take up more than 50% of image width
                if bw > w * 0.50:
                    continue
                # Or more than 65% of image height
                if bh > h * 0.65:
                    continue

                # ── KEY: Reject regions touching 3+ image edges ──
                # (a window is contained within the wall, not flush with edges)
                edges_touched = 0
                if x <= 2: edges_touched += 1
                if y <= 2: edges_touched += 1
                if (x + bw) >= w - 2: edges_touched += 1
                if (y + bh) >= h - 2: edges_touched += 1
                if edges_touched >= 3:
                    continue  # touches too many edges → it's a wall/ceiling, not a window

                # Rectangularity check (moderate — window frames reduce fill)
                rect_area = bw * bh
                rectangularity = area / rect_area if rect_area > 0 else 0
                if rectangularity < 0.40:
                    continue

                # ── Brightness check: must be genuinely bright ──
                gray_region = gray[y:y+bh, x:x+bw]
                region_mean = float(gray_region.mean())
                if region_mean < 140:
                    continue  # not bright enough to be a window

                # Color analysis
                region = image[y:y+bh, x:x+bw]
                color_std = float(region.std())
                if color_std > 60:
                    continue  # too colorful (curtain/wallpaper)

                # Position: window center in upper 55% of image
                center_y = y + bh // 2
                if center_y > h * 0.55:
                    continue

                # Score: higher = more likely a window
                score = (
                    rectangularity * 5
                    + min(region_mean / 50, 4)     # brighter = better
                    + max(0, 50 - color_std) / 10   # less colorful = better
                    + max(0, 1 - center_y / h) * 2  # higher = better
                )

                mask = np.zeros((h, w), dtype=np.uint8)
                cv2.drawContours(mask, [cnt], -1, 255, -1)
                all_candidates.append((mask, RegionBox(x, y, bw, bh), score))

        # Remove overlapping candidates (keep highest score)
        all_candidates.sort(key=lambda c: c[2], reverse=True)
        filtered = self._nms_regions(all_candidates, iou_threshold=0.25)

        combined = filtered[:4]
        if combined:
            m, b = zip(*combined)
            return list(m), list(b)
        return [], []

    # ══════════════════════════════════════════════════════════════════
    #  4. PLACEABLE SPACES — open floor areas, object-aware
    #
    #  Key improvement: uses GrabCut-inspired foreground mask to detect
    #  where a person/large object is sitting on the floor, then
    #  excludes those cells from placeable zones.
    # ══════════════════════════════════════════════════════════════════
    def _detect_placeable(self, image, h, w, floor_mask, window_boxes):
        if floor_mask is None:
            return [], []

        gray  = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        edges = cv2.Canny(gray, 40, 130)

        # ── Detect occupied regions (person / large objects) ──────────
        occupancy = self._build_occupancy_mask(image, h, w, edges)

        # ── Sliding window over floor area ────────────────────────────
        cell_h = max(h // 16, 12)
        cell_w = max(w // 16, 12)

        open_mask = np.zeros((h, w), dtype=np.uint8)
        EDGE_THRESHOLD    = 0.22
        OCCUPANCY_THRESHOLD = 0.55

        for y0 in range(0, h, cell_h // 2):
            for x0 in range(0, w, cell_w // 2):
                y1 = min(y0 + cell_h, h)
                x1 = min(x0 + cell_w, w)

                # Must be on the floor
                if floor_mask[y0:y1, x0:x1].mean() < 80:
                    continue

                # Must have low edge density
                if edges[y0:y1, x0:x1].mean() / 255.0 > EDGE_THRESHOLD:
                    continue

                # Must NOT be mostly occupied by a person/object
                if occupancy[y0:y1, x0:x1].mean() > OCCUPANCY_THRESHOLD:
                    continue

                open_mask[y0:y1, x0:x1] = 255

        # Exclude columns under windows
        for wb in window_boxes:
            pad  = int(wb.w * 0.10)
            x_lo = max(wb.x - pad, 0)
            x_hi = min(wb.x + wb.w + pad, w)
            open_mask[:, x_lo:x_hi] = 0

        # Morphological cleanup — merge nearby open patches
        k_merge = cv2.getStructuringElement(cv2.MORPH_RECT, (cell_w * 2, cell_h * 2))
        k_clean = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (10, 10))
        open_mask = cv2.morphologyEx(open_mask, cv2.MORPH_CLOSE, k_merge)
        open_mask = cv2.morphologyEx(open_mask, cv2.MORPH_OPEN,  k_clean)

        n, labels, stats, _ = cv2.connectedComponentsWithStats(open_mask, connectivity=8)

        # Minimum zone: 2% of image
        min_zone_area = int(h * w * 0.02)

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
        
        # If no placeable space is detected but we have a floor, create a default fallback space
        if not combined:
            floor_indices = np.where(floor_mask > 0)
            if len(floor_indices[0]) > 0:
                fy_min, fy_max = np.min(floor_indices[0]), np.max(floor_indices[0])
                fx_min, fx_max = np.min(floor_indices[1]), np.max(floor_indices[1])
                
                fw = fx_max - fx_min
                fh = fy_max - fy_min
                
                pw = int(fw * 0.6)
                ph = int(fh * 0.6)
                px = fx_min + int(fw * 0.2)
                py = fy_min + int(fh * 0.2)
                
                if pw > 30 and ph > 20:
                    mask = np.zeros((h, w), dtype=np.uint8)
                    mask[py:py+ph, px:px+pw] = 255
                    mask = cv2.bitwise_and(mask, floor_mask)
                    
                    intersect_indices = np.where(mask > 0)
                    if len(intersect_indices[0]) > 0:
                        iy_min, iy_max = np.min(intersect_indices[0]), np.max(intersect_indices[0])
                        ix_min, ix_max = np.min(intersect_indices[1]), np.max(intersect_indices[1])
                        masks.append(mask)
                        boxes.append(RegionBox(ix_min, iy_min, ix_max - ix_min, iy_max - iy_min))
        else:
            m, b = zip(*combined)
            masks = list(m)[:4]
            boxes = list(b)[:4]

        return masks, boxes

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
        foreground = (L < bg_luminance * 0.55).astype(np.uint8) * 255

        # Also include high-edge-density regions (furniture legs, objects)
        edge_dense = (edges > 0).astype(np.uint8) * 255

        # Combine
        combined = cv2.bitwise_or(foreground, edge_dense)

        # Dilate to fill gaps
        k = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        combined = cv2.dilate(combined, k, iterations=1)

        return combined

    # ══════════════════════════════════════════════════════════════════
    #  5. DOORS — vertical-frame-pair + floor-connection approach
    #
    #  Strategy:
    #    1. Detect floor first (doors must reach the floor).
    #    2. Find strong vertical edges (door frames) via Sobel-X.
    #    3. Pair vertical edges that are door-width apart.
    #    4. Verify the region between is uniform and contrasts with wall.
    #    5. Supplement with dark-opening detection for open doorways.
    # ══════════════════════════════════════════════════════════════════
    def _detect_doors(self, image, h, w, wall_boxes):
        # ── Pre-compute floor position ──
        _, floor_box = self._detect_floor(image, h, w)
        floor_y = floor_box.y if floor_box else int(h * 0.65)

        gray = cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
        gray_blur = cv2.GaussianBlur(gray, (5, 5), 0)
        hsv = cv2.cvtColor(image, cv2.COLOR_BGR2HSV)

        candidates = []

        # ── Helper: validate a door candidate region ──────────────────
        def _validate_door(x, y, dw, dh, score_base=0):
            """Strict validation for door candidates. Returns (mask, RegionBox, score) or None."""
            aspect_h = dh / max(dw, 1)
            if not (1.4 < aspect_h < 5.0):
                return None
            if dh < h * 0.15 or dh > h * 0.85:
                return None
            if dw > w * 0.30:
                return None
            # Must NOT start at very top (wall is above door)
            if y < h * 0.02:
                return None

            # ── CRITICAL: Door bottom must connect to floor ──
            bottom = y + dh
            gap_to_floor = floor_y - bottom
            if gap_to_floor > h * 0.08:
                return None  # doesn't reach the floor

            # Must NOT be at image side edges (image boundary, not a door)
            margin = max(w * 0.02, 5)
            if x <= margin and (x + dw) >= (w - margin):
                return None  # spans nearly full width
            if x <= margin and dw < w * 0.15:
                return None  # narrow strip at left edge
            if (x + dw) >= (w - margin) and dw < w * 0.15:
                return None  # narrow strip at right edge

            # Rectangularity check
            region_mask = gray[y:y+dh, x:x+dw]
            if region_mask.size == 0:
                return None

            # Not too bright + uniform (that would be a window)
            reg_mean = float(region_mask.mean())
            reg_std = float(region_mask.std())
            if reg_std < 5 and reg_mean > 220:
                return None

            # Contrast with wall above: door must differ from wall above lintel
            lintel_h = max(int(dh * 0.10), 10)
            wall_y0 = max(0, y - lintel_h)
            if wall_y0 < y - 3:
                wall_above = float(gray[wall_y0:y, x:x+dw].mean())
                contrast = abs(reg_mean - wall_above)
                if contrast < 8:
                    return None  # too similar to wall
            else:
                contrast = 0

            # Vertical frame edge check: door should have stronger vertical
            # edges on its left and right sides than a typical wall region
            sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=3)
            abs_sx = np.uint8(np.clip(np.abs(sobel_x), 0, 255))
            frame_w = max(dw // 6, 4)
            # Left frame strip
            lx0 = max(0, x - frame_w)
            left_strip = float(abs_sx[y:y+dh, lx0:x+frame_w].mean())
            # Right frame strip
            rx0 = max(0, x + dw - frame_w)
            rx1 = min(w, x + dw + frame_w)
            right_strip = float(abs_sx[y:y+dh, rx0:rx1].mean())
            # Interior strip (center of door — should have fewer edges)
            cx0 = x + dw // 4
            cx1 = x + 3 * dw // 4
            interior = float(abs_sx[y:y+dh, cx0:cx1].mean())

            # At least one frame edge should be stronger than interior
            frame_strength = max(left_strip, right_strip)
            if frame_strength < 8:
                return None  # no visible door frame edges

            score = (
                score_base
                + min(aspect_h, 3.5) / 3.5 * 3
                + ((y + dh) / h) * 2       # lower bottom = better
                + min(contrast, 50) / 15     # wall contrast bonus
                + min(frame_strength, 40) / 20  # frame edge bonus
                + (dh / h) * 2               # taller = better
            )

            mask = np.zeros((h, w), dtype=np.uint8)
            cv2.rectangle(mask, (x, y), (x + dw, y + dh), 255, -1)
            return (mask, RegionBox(x, y, dw, dh), score)

        # ── Strategy A: Vertical frame-pair detection ──────────────
        # Find strong vertical edges, then look for door-frame pairs
        sobel_x = cv2.Sobel(gray, cv2.CV_64F, 1, 0, ksize=5)
        abs_sobel = np.uint8(np.clip(np.abs(sobel_x), 0, 255))

        # Find vertical lines via column-wise edge strength
        # Accumulate edge strength per column in the wall zone (above floor)
        wall_zone = abs_sobel[:floor_y, :]
        col_strength = wall_zone.sum(axis=0).astype(np.float64)

        # Find columns with above-average edge strength
        if col_strength.max() > 0:
            avg_col = col_strength.mean()
            strong_cols = np.where(col_strength > avg_col * 2.5)[0]

            # Group consecutive strong columns into "edge strips"
            if len(strong_cols) > 0:
                groups = []
                start = strong_cols[0]
                prev = strong_cols[0]
                for c in strong_cols[1:]:
                    if c - prev > 5:
                        groups.append((start, prev))
                        start = c
                    prev = c
                groups.append((start, prev))

                # For each pair of edge strips that are door-width apart,
                # test as a door candidate
                min_door_w = int(w * 0.05)
                max_door_w = int(w * 0.25)
                for i, (lx0, lx1) in enumerate(groups):
                    left_x = (lx0 + lx1) // 2
                    for j, (rx0, rx1) in enumerate(groups):
                        if j <= i:
                            continue
                        right_x = (rx0 + rx1) // 2
                        door_w = right_x - left_x
                        if door_w < min_door_w or door_w > max_door_w:
                            continue

                        # Scan vertically for the door region
                        # Look from floor upward for a uniform region
                        for door_h_pct in [0.55, 0.45, 0.35, 0.25]:
                            door_h = int(h * door_h_pct)
                            if door_h < h * 0.15:
                                continue
                            door_y = floor_y - door_h
                            if door_y < 0:
                                continue

                            region = gray_blur[door_y:floor_y, left_x:right_x]
                            if region.size == 0:
                                continue
                            reg_std = float(region.std())
                            if reg_std > 45:
                                continue  # not uniform enough

                            result = _validate_door(left_x, door_y, door_w, door_h, score_base=2)
                            if result:
                                candidates.append(result)

        # ── Strategy B: Dark-opening detection (open doorways) ──────
        # Open doorways appear as very dark rectangular regions
        # Use adaptive threshold to find dark areas
        adaptive = cv2.adaptiveThreshold(
            gray, 255, cv2.ADAPTIVE_THRESH_GAUSSIAN_C,
            cv2.THRESH_BINARY_INV, 51, 5
        )
        k_close = cv2.getStructuringElement(cv2.MORPH_RECT, (10, 20))
        adaptive = cv2.morphologyEx(adaptive, cv2.MORPH_CLOSE, k_close)
        k_open = cv2.getStructuringElement(cv2.MORPH_RECT, (8, 8))
        adaptive = cv2.morphologyEx(adaptive, cv2.MORPH_OPEN, k_open)

        contours, _ = cv2.findContours(adaptive, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
        for cnt in contours:
            area = cv2.contourArea(cnt)
            if area < h * w * 0.008 or area > h * w * 0.25:
                continue
            x, y, bw, bh = cv2.boundingRect(cnt)
            # Dark regions must reach the floor
            if (y + bh) < floor_y - h * 0.08:
                continue
            # Must be tall and narrow
            aspect_h = bh / max(bw, 1)
            if not (1.3 < aspect_h < 5.0):
                continue
            if bw > w * 0.30:
                continue
            # Must be actually dark (not just any contour)
            region_mean = float(gray[y:y+bh, x:x+bw].mean())
            if region_mean > 120:
                continue  # not dark enough for an open doorway

            rect_area = bw * bh
            rectangularity = area / rect_area if rect_area > 0 else 0
            if rectangularity < 0.35:
                continue

            result = _validate_door(x, y, bw, bh, score_base=3)
            if result:
                candidates.append(result)

        # ── Strategy C: HSV colour segmentation (supplementary) ─────
        # Broader colour ranges to catch various door tones
        colour_ranges = [
            # Wood tones (very broad: light pine to dark walnut)
            ((5, 15, 30), (40, 220, 210)),
            # Neutral/white doors
            ((0, 0, 120), (180, 35, 240)),
            # Cool-toned doors (cyan/grey — fluorescent lighting)
            ((80, 10, 40), (140, 100, 200)),
        ]

        for lower, upper in colour_ranges:
            colour_mask = cv2.inRange(hsv, np.array(lower), np.array(upper))
            k_c = cv2.getStructuringElement(cv2.MORPH_RECT, (12, 20))
            cleaned = cv2.morphologyEx(colour_mask, cv2.MORPH_CLOSE, k_c)
            k_o = cv2.getStructuringElement(cv2.MORPH_RECT, (6, 6))
            cleaned = cv2.morphologyEx(cleaned, cv2.MORPH_OPEN, k_o)

            contours, _ = cv2.findContours(cleaned, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            for cnt in contours:
                area = cv2.contourArea(cnt)
                if area < h * w * 0.01 or area > h * w * 0.20:
                    continue
                x, y, bw, bh = cv2.boundingRect(cnt)
                result = _validate_door(x, y, bw, bh, score_base=1)
                if result:
                    candidates.append(result)

        # ── NMS and return ──
        filtered = self._nms_regions(candidates, iou_threshold=0.35)
        result = filtered[:3]
        if result:
            m, b = zip(*result)
            return list(m), list(b)
        return [], []

    def _nms_regions(self, candidates, iou_threshold=0.30):
        """Non-maximum suppression for region candidates.
        candidates: list of (mask, RegionBox, score), sorted by score descending.
        Returns list of (mask, RegionBox) with overlapping ones removed.
        """
        if not candidates:
            return []

        kept = []
        for mask, box, score in candidates:
            overlap = False
            for _, kept_box in kept:
                # Compute IoU of bounding boxes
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

    # ══════════════════════════════════════════════════════════════════
    #  6. BLOCKED ZONES — below each detected window
    # ══════════════════════════════════════════════════════════════════
    def _detect_blocked(self, h, w, window_boxes):
        masks, boxes = [], []
        for wb in window_boxes:
            y_top = wb.y + wb.h
            y_bot = h
            x_lo  = max(wb.x - int(wb.w * 0.1), 0)
            x_hi  = min(wb.x + wb.w + int(wb.w * 0.1), w)
            if y_top >= y_bot or x_lo >= x_hi:
                continue
            mask = np.zeros((h, w), dtype=np.uint8)
            mask[y_top:y_bot, x_lo:x_hi] = 255
            masks.append(mask)
            boxes.append(RegionBox(x_lo, y_top, x_hi - x_lo, y_bot - y_top))
        return masks, boxes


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
