# Code map

## The scan, end to end
`frontend/pages/scanner.html` → `assets/js/pages/scannerPage.js` → `POST /api/upload`
(`backend/app/api/upload.py`) → `ImageProcessor.process()` (`backend/app/services/image_processor.py`).

`process()` order — change it there, and update `docs/guides/architecture.md` §3.2:
validate → save → resize (≤1280 w) → ArUco → YOLOv8-seg → RoomAnalyser (classical masks) →
LLM ScenePipeline (advisory) → SegFormer floor/contact masks → metrology → horizon/height/lens →
camera pose (marker or assumed) → free space on the floor grid → re-aim pose → room style →
CLIP recommend → fit labels → depth occlusion (+ cache for recuts) → placement frame → debug grid → response.

## Where things live
| Concern | File |
|---------|------|
| App wiring, startup, DI overrides | `backend/app/main.py` |
| Settings / `.env` keys | `backend/app/config.py`, `backend/.env.example` |
| Camera pose, horizon, height, lens, view frame | `backend/app/cv/camera_pose.py` |
| Free floor grid, best spot, fit verdicts, placement export | `backend/app/cv/free_space.py` |
| Marker/contextual/relative measurement tiers | `backend/app/cv/metrology.py` |
| Floor segmentation (SegFormer ADE20K) | `backend/app/cv/scene_parse.py` |
| Depth + occlusion layer (MiDaS) | `backend/app/cv/depth.py` |
| Recent scans kept for occlusion recuts | `backend/app/services/scene_cache.py` |
| 1 m debug grid image | `backend/app/cv/floor_debug.py` |
| Recommendation ranking | `backend/app/services/recommendation_service.py`, `room_style.py`, `clip_service.py` |
| Catalog build / seed | `backend/scripts/build_catalog.py`, `backend/app/db/seed.py`, `backend/app/data/furniture_types.py` |
| DB tables | `backend/app/db/models.py` |
| 3D stage over the photo | `frontend/assets/js/components/model3dStage.js` |
| Rotate 360 / Move toggles | `frontend/assets/js/components/placementControls.js` |
| Floor maths in the browser | `frontend/assets/js/utils/floorFrame.js` |
| API URLs | `frontend/config.js` |

## Tests
| File | Covers |
|------|--------|
| `backend/tests/test_camera_pose.py` | PnP round trip, ambiguity, assumed pose, horizon, height, lens, client re-aim, view frame |
| `backend/tests/test_free_space.py` | Grid, placement, clearance, areas, fit, placement export, marker-grid regression |
| `backend/tests/test_occlusion_refresh.py` | Scene cache, occlusion recut |
| `backend/tests/test_30_percent.py` | Validator, legacy static catalog, ArUco, RoomAnalyser smoke |
| `backend/scripts/e2e_scanner_placement.py` | Browser: real scan + toggles (needs both servers) |
