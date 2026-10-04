# Change log

Newest first. One entry per meaningful change: what, why, and where to look.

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
