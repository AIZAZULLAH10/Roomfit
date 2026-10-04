# Known issues

Ordered by how much they matter for the demo/viva. Remove an entry when it is fixed.

| # | Issue | Where | Notes / fix idea |
|---|-------|-------|------------------|
| 1 | Markerless floor frame is **left-handed** (mirror of glTF). The collision check accounts for it, but `<model-viewer>` still renders orbit angles as if right-handed, so for pieces far off-centre the side of the piece you see may be mirrored. | `cv/camera_pose.py: estimate_assumed` | Negate X in the assumed frame (homography column, camera, grid) and re-run all tests + e2e. Not yet verified visually. |
| 2 | Scan request blocks the server: `upload_image` is `async def` but calls heavy sync work (~10–30 s). | `api/upload.py` | Make it `def`, or `run_in_threadpool`, or a job queue. |
| 3 | Stale test `test_rejects_too_small_image` (validator no longer enforces a minimum size). | `tests/test_30_percent.py` | Delete the test or re-add a size check. |
| 4 | Home hero says "61 Products"; catalog has 153. | `frontend/index.html` | Update or load the count from the API. |
| 5 | Metrology `CALIBRATED_ERROR_PCT = 8 %` is a placeholder, not measured. | `cv/metrology.py` | Tape-measure validation study. |
| 6 | Marker poses: backend fit assumes width across the view; the piece now starts facing the camera, so these agree only for roughly centred pieces. | `cv/free_space.py: fits` | Pass the facing yaw into the fit test, or test the rotated footprint server-side too. |
| 7 | `EasyPaisa` labels exist in frontend/email maps but the backend only accepts `cod`/`nayapay`. | `checkoutPage.js`, `adminPage.js`, `mailer.py` | Remove or implement. |
| 8 | Review rate limiter is in memory (resets on restart, per process). | `api/reviews.py` | Fine for the project; mention in viva. |
| 9 | `<model-viewer>` loads from the jsDelivr CDN — offline demos lose the 3D preview. | `components/model3dStage.js` | Vendor the script under `frontend/assets/vendor/`. |
| 10 | A killed auto-repack left `.git/objects/pack/tmp_pack_*` (~5.5 GB). | `.git/` | Safe to delete the `tmp_pack_*` file when no git process is running. |
