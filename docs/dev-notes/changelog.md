# Change log

Newest first. One entry per meaningful change: what, why, and where to look.

## 2026-10-05 — Comfortable preview size; portrait field of view
- **Fix: furniture 25 % too small in portrait photos.** `<model-viewer>` applies `field-of-view` to the
  narrower side of the viewport, so a portrait stage needs the horizontal angle (`narrowSideFovDeg` in
  `model3dStage.js`, set on every layout). The browser check now compares the viewer's vertical angle
  with the backend's `fov_deg` instead of with the attribute.
- **Preview clamped to 15–45 % of the photo width when the scale is estimated** (`displayScaleFor`,
  `MIN/MAX_DISPLAY_WIDTH_FRAC`), via the `scale` attribute. A "Preview size adjusted for viewing" note
  (`#staged-size-note`) shows when it applies. Marker scans are never resized; dimensions, fit labels
  and placement checks keep the real size. Browser check asserts the share and the note.

## 2026-10-05 — Bathroom category removed
- **Bathroom is no longer a room.** Its only products, the two vanities (ids 79, 95), were deleted
  from `products`, from `catalog_manifest.json`, and with their GLBs, thumbnails and source models.
  No order, review, feedback or event referenced them.
- `furniture_types.py`: the `vanities` type and its `v2/cabints` "vanity" rule are gone, so a
  catalogue rebuild skips any vanity model ("no matching furniture type") instead of restoring it.
- Footer link and home-page Bedroom card updated. Catalogue is now 151 models / 25 types / 6 rooms.
- The ResNet18 classifier still lists `vanities` among its 24 classes; removing it needs retraining.

## 2026-10-04 — branch `feature/placement-controls`
- **Rotate 360 / Move toggles** in the scanner's 3D preview, constrained to free floor.
  See [placement-controls.md](placement-controls.md). Commits `bca89da`, `6abf2fd`.
- **Fix: furniture rendered from beneath the floor.** `<model-viewer>` rejected long decimal
  attributes and fell back to 180° elevation. Numbers now rounded (`num()` in `model3dStage.js`).
- **Fix: furniture ~1.5× too large.** Field of view was clamped to 30°; now min/max set to the photo's.
- **Pieces start facing the camera** (they showed their back).
- **Fix: marker scans ignored floor between camera and marker.** New view frame on `CameraPose`;
  free space and the debug grid use it. Commit `4d7322a`.
  See [frames-and-geometry.md](frames-and-geometry.md).
- `floor_to_pixels` returns NaN behind the camera (matches its docstring).
- New: `POST /api/occlusion`, `scene_analysis.placement`, `services/scene_cache.py`,
  `scripts/e2e_scanner_placement.py`, these dev notes, root `CLAUDE.md`.

## 2026-10-04 — checkpoint `807fadf` (on `main`)
- Folder reorganisation: guides → `docs/guides/` (+ `legacy/`), reports → `docs/reports/`,
  debug scripts out of `backend/tests/` into `backend/scripts/debug/`.
- Guides rewritten for the current codebase (viva Q&A, glossary, CV, recommendation, database, setup).
