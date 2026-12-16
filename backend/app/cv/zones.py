"""
Splitting free floor into separate, rectangular empty zones.

Free floor is rarely one clean shape. Around existing furniture it is an L, a
crescent or two patches joined by a narrow corridor, and describing that as a
single bounding box (what the pipeline used to do) both overstates the space
and hides the second patch entirely.

A rectangle is what furniture needs, so the free area is covered greedily by
rectangles: take the largest all-free rectangle, record it, remove it, repeat.
Greedy is not an optimal cover, but each step is exact (the histogram method
in `free_space`) and the result reads naturally — the biggest usable area is
always Zone 1, and a patch only becomes a zone if it can hold something.

The same function serves both frames the project works in: a down-sampled
image mask (pixels, in the room analyser) and the top-down floor grid
(metres, in the 3D room service). It only ever sees a boolean grid.

Nothing here raises on bad input; an empty or degenerate grid yields [].
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

import cv2
import numpy as np

from app.cv.free_space import _largest_rect_anywhere

#: Upper bound on zones per room. Beyond this the extra rectangles are
#: slivers left over between the real ones, not places a shopper would use.
MAX_ZONES: Final[int] = 12

#: Safety stop for the greedy loop: rectangles rejected for being too thin
#: are removed and the loop continues, so it needs a bound of its own.
_MAX_ITERATIONS: Final[int] = 60


@dataclass(frozen=True)
class GridRect:
    """An all-free rectangle in grid cells, inclusive on every side."""

    top: int
    bottom: int
    left: int
    right: int

    @property
    def width(self) -> int:
        return self.right - self.left + 1

    @property
    def height(self) -> int:
        return self.bottom - self.top + 1

    @property
    def area(self) -> int:
        return self.width * self.height


def split_rectangles(
    free: np.ndarray,
    *,
    min_area_cells: int,
    min_side_cells: int = 1,
    gap_cells: int = 0,
    max_count: int = MAX_ZONES,
) -> list[GridRect]:
    """Cover a boolean free grid with non-overlapping rectangles, largest first.

    `min_area_cells` and `min_side_cells` are the smallest rectangle worth
    calling a zone; anything smaller is noise or a corridor. `gap_cells`
    keeps neighbouring zones apart by that many cells, so two zones never
    share an edge and read as one.
    """
    if free is None or free.ndim != 2 or free.size == 0:
        return []
    grid = np.asarray(free, dtype=bool).copy()
    rects: list[GridRect] = []

    for _ in range(_MAX_ITERATIONS):
        if len(rects) >= max_count or not grid.any():
            break
        top, bottom, left, right = _largest_rect_anywhere(grid)
        if top < 0:
            break
        rect = GridRect(top, bottom, left, right)
        if rect.area < min_area_cells:
            # The largest remaining rectangle is already too small, so every
            # other one is too: nothing further can qualify.
            break

        # Remove it whether or not it qualifies. A long thin strip fails the
        # side test but would otherwise be found again on every iteration.
        r0, r1 = max(top - gap_cells, 0), bottom + gap_cells + 1
        c0, c1 = max(left - gap_cells, 0), right + gap_cells + 1
        grid[r0:r1, c0:c1] = False

        if min(rect.width, rect.height) >= min_side_cells:
            rects.append(rect)

    return rects


def downsample_mask(mask: np.ndarray, cell_px: int) -> np.ndarray:
    """Image mask -> boolean grid, a cell free only when it is wholly free.

    "Wholly" rather than "mostly": a rectangle built from these cells is then
    guaranteed free at full resolution, which is the promise a zone makes.
    """
    if mask is None or mask.size == 0 or cell_px < 1:
        return np.zeros((0, 0), dtype=bool)
    h, w = mask.shape[:2]
    rows, cols = h // cell_px, w // cell_px
    if rows == 0 or cols == 0:
        return np.zeros((0, 0), dtype=bool)
    free = (mask[: rows * cell_px, : cols * cell_px] > 127).astype(np.uint8)
    # A cell is all-free iff its minimum is 1; erode-then-sample gives that
    # without a Python loop.
    eroded = cv2.erode(free, np.ones((cell_px, cell_px), np.uint8), anchor=(0, 0))
    return eroded[::cell_px, ::cell_px][:rows, :cols] > 0
