# Rotate 360 / Move — design notes

Added on branch `feature/placement-controls` (2026-10). Lets the shopper turn and move the staged
3D piece **only where it physically fits**.

## Behaviour
- Two toggles in the staged toolbar, **both off by default**; one active at a time; clicking the
  active one turns it off. Off = the preview is a picture and the page scrolls over it.
- **Rotate:** horizontal drag, one stage width = 360°. Step buttons turn ±30°.
- **Move:** drag the piece across the floor; it keeps the grab offset (no jump to the pointer).
- **Constraint:** the whole footprint (real width × depth, turned, + margin) must be on free floor.
  Unseen floor is blocked → cannot leave the photo or stand on anything.
- **Blocked move:** try (x, z), then x only, then z only (slides along obstacles), else stay put.
- **Oversized piece** (doesn't fit where it stands): may turn freely (it may fit once turned), may not
  move until it fits.
- **Reset:** back to the backend's spot, facing the camera. New product → same.
- **Fit line:** after a move/turn that fits → "Fits this space"; otherwise the backend's label.
- **Occlusion:** hidden while dragging (it belongs to the old spot); on release
  `POST /api/occlusion` recuts it; stale responses are ignored (request counter).
- **Floor grid view** switches modes off (the piece is hidden then).
- "Blocked" toasts are throttled to one per 1.8 s.

## Pieces
| Layer | File | Role |
|-------|------|------|
| Backend | `cv/free_space.py: placement_frame()` | Exports homography, view frame, camera, grid, margin |
| Backend | `services/scene_cache.py` + `ImageProcessor.refresh_occlusion()` | Keeps last 8 scans' depth (float16) for recuts |
| Backend | `api/upload.py: POST /api/occlusion` | `{upload_id, x, y}` → `{occlusion_url}` (null = nothing in front / expired) |
| Frontend | `utils/floorFrame.js` | Pure maths: pixel↔floor, orbitTo, footprintIsFree, handedness |
| Frontend | `components/placementControls.js` | Toggles, pointer handling (rAF-throttled), collision, sliding |
| Frontend | `components/model3dStage.js` | Shows a placement: `setPlacement({thetaDeg, phiDeg, radiusM, targetPct, yawDeg})` |
| Frontend | `pages/scannerPage.js` | Wiring: `_bindPlacement`, `_showPlacementFit`, occlusion refresh |

## How it was verified
1. `pytest` — client re-aim reproduces the server orbit (marker + assumed); grid export decodes to the
   server grid; marker grid covers floor in front of the camera; cache + recut behaviour.
2. Node, against real `placement` JSON from the backend: round trips, orbit, obstacle blocks, a long piece
   that fits as placed collides when turned 90°, above-horizon → null.
3. `backend/scripts/e2e_scanner_placement.py` in Edge on a real scan: 10/10 checks, screenshots inspected.

## Ideas not done (deliberately)
- Snapping the yaw to walls; lifting off the floor; manual scaling (would break real-size fit claims).
- Recomputing the *backend* fit status for the moved position (the client's "fits here" is the same test).
