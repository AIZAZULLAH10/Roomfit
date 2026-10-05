# Computer Vision & Geometry — how a photo becomes a metric floor plan

This is the part of the project that makes it more than "a furniture store with AI buzzwords".
If you understand this document you can defend the project.

Source files: `backend/app/services/image_processor.py` (the conductor) and
`backend/app/cv/` — `camera_pose.py`, `free_space.py`, `metrology.py`, `scene_parse.py`,
`depth.py`, `floor_debug.py`, `glb_geometry.py`, `glb_io.py`.

---

## 0. The core problem

From **one 2-D photo** we want to know:

1. Which pixels are **floor you could stand furniture on**?
2. **How many metres** is that floor? (a sofa is 2.2 m — will it fit?)
3. Where is the **camera**, so a 3-D model can be drawn standing on that floor and look right?

A single photo has no depth and no scale. We recover them from **evidence**, using three
increasingly weaker evidence tiers (see §3). Everything is built on one idea:

> **A flat floor seen by a camera is described exactly by a 3×3 homography.**
> If we know the camera's height, tilt and focal length, every floor pixel maps to a
> real-world (X, Z) position in metres, and back.

---

## 1. Stage A — Understanding the pixels (what is floor?)

### 1.1 What did *not* work (and why it matters in the viva)
`scene_parse.py` documents four failed approaches, each measured on real photos:

| Attempt | Why it failed |
|---------|---------------|
| Brightness ("dark = furniture") | In a pale-walled room with a dark wood floor it marked the **floor itself** as furniture (89 % of the frame). |
| Edge density ("bare floor is smooth") | Wood grain scored 0.32 vs a coffee table's 0.26 — the floor was the *busiest* thing in the room. |
| Monocular depth trend | Bare floor deviated 6.75σ, a sofa 5.11σ — no threshold separates them. |
| COCO object detection (YOLO) | COCO only knows couch/chair/dining-table indoors. It **missed the coffee table, ottomans and rug** — exactly the things standing on the floor. |

The common failure: *inferring semantics from statistics*.

### 1.2 What works: semantic segmentation
**SegFormer-B0 trained on ADE20K** (`nvidia/segformer-b0-finetuned-ade-512-512`) labels every pixel with
one of 150 classes, including `floor`, `rug`, `coffee table`, `ottoman`, `sofa`, `armchair`. So the model
*answers the question directly*.

* `standable_mask` = pixels labelled floor / rug / earth / land (a rug counts — you can place a chair on it).
* `contact_mask` = furniture pixels with floor **just below** them: the line where a sofa meets the floor.
  Projected on the floor plane that line is the true front edge of the furniture's footprint.
* Input is resized keeping aspect ratio (long side 640, multiple of 32) so portrait photos are not squashed.
* Morphological open/close removes pinholes and specks.
* Runs ≈1.6 s on CPU. If the model is unavailable the classical `RoomAnalyser` masks are used instead.

### 1.3 Other detectors in this stage
* **YOLOv8n-seg** (`object_detector.py`, COCO, conf ≥ 0.20): people, chairs, sofas, beds, tables, fridge, TV…
  Used as **size references** (a person is ~1.7 m, a door ~2.05 m) and to carve footprints out of free space.
* **Classical `RoomAnalyser`** (`room_analyser.py`, ~1,150 lines): floor, walls, windows, doors using
  heuristics — a floor colour seeded from the bottom strip of the frame in Lab space (bottom-connected, homogeneous,
  lower 45 % of the image), Canny/Sobel edges, brightness and HSV tests — with *strict* acceptance rules
  ("prefer a missed detection to a false one"). Its door detections feed the metrology size references.
  It is the **fallback** when SegFormer is missing — and, as §1.1 shows, exactly the kind of statistics-based inference that fails on tricky rooms.

---

## 2. Stage B — Camera geometry

### 2.1 With a marker (measured) — `CameraPoseEstimator.estimate`
A printed **ArUco marker** (dictionary `DICT_4X4_50`, black square **20 cm**) lying flat on the floor is
a square of known size → four correspondences between 3-D points and image points.

* `cv2.solvePnPGeneric` with `SOLVEPNP_IPPE_SQUARE` (specialised for planar squares) returns rotation `R` and translation `t`.
* **Two-fold ambiguity.** A square seen in perspective admits two near-identical poses (mirror twins). Physics decides:
  the right one puts the camera **above** the floor (0.2 m < height < 6 m, < 30 m away). An iterative solver backs up the
  near-frontal case where IPPE is ill-conditioned.
* **Reprojection error** must be ≤ 4 px or the pose is rejected (fall back to 2-D / assumed).
* A marker smaller than 4 % of the image diagonal is rejected (noise dominates).
* World frame matches **glTF**: +Y up, floor at y = 0, metres, marker at the origin. (`_MARKER_TO_WORLD` is a proper rotation — unit-tested.)
* The floor→image **homography** is `K · [r1, −r2, t]` (two columns of the rotation survive because floor points have marker-z = 0).

### 2.2 Without a marker (assumed) — `estimate_assumed`
Only **one thing is assumed: the camera height** (default 1.5 m). Everything else is read from the image:

For a level camera a floor pixel at row `y` below the horizon row `y_h` is at distance

```
distance = camera_height × focal / (y − y_h)
lateral  = (x − cx) / focal × distance
```
So the **horizon row** and the **focal length** decide every distance. Both are estimated:

**Horizon from the room's own lines** (`estimate_horizon_from_lines`)
1. Detect line segments (LSD; Hough as backup), keep long, oblique ones (10°–80°) — floor/wall joins, ceiling edges, skirting, frames.
2. In a photo these converge at **vanishing points, all of which lie on the horizon**.
3. **RANSAC**: intersect random segment pairs, score by how many segments aim at the point (within 2°), keep the best (≥ 6 supporters).
4. Refine by weighted least squares → the point's **row = horizon row**. Works even in an *empty* room (no objects needed).

**Camera height from standing objects** (`estimate_camera_height`)
* The horizon cuts every standing object at exactly *eye level*, so
  `camera_height = object_height × (y_base − y_horizon) / (y_base − y_top)`.
* Object heights come from priors (door 205 cm, person 170 cm, fridge 175 cm, chair 90 cm…).
* Only **upright** detections count (a person lying on a bed is rejected by an aspect-ratio test).
* A **weighted median** (reliability × detector confidence) is taken, with the usual 1.5 m standing height as one more "witness" — so one misread box cannot move the camera, but a confident door can.
* Plausible range 0.5–2.2 m.

**Lens / focal length** (`lens_hfov_deg`)
* EXIF *FocalLengthIn35mmFilm* → pixels via the 43.27 mm frame diagonal (resize-proof, aspect-proof).
* No EXIF (screenshots, chat apps): assume **65° across the long side** — important so portrait photos aren't treated as ultra-wide
  (that bug drew furniture ~1.6× too large).

If no horizon can be read at all, a **level camera** is assumed (an earlier 12° down-tilt guess drew furniture ~2× too large on real photos).
The pose is tagged `source = "assumed"` and the UI says "estimated scale".

### 2.3 The view frame (camera-centred floor coordinates)
The free-space grid and the debug grid walk a fixed window: **X ±4 m, Z 0.5–8 m ahead**. That window only means
something measured from the camera. Markerless poses already put the camera at the origin; marker poses are centred
on the *marker*, so the window used to start half a metre past the marker and ignore all floor between the camera and
the marker. `CameraPose.view_to_floor` now maps camera-centred coordinates (X across the picture, Z ahead) into the
marker's frame, derived from the camera's right-hand axis laid flat on the floor. Markerless behaviour is unchanged.

### 2.4 Debug grid (`floor_debug.py`)
Draws a **1 m grid on the solved floor** using the same homography the placement uses. If the grid lies flat and its squares look
square, the pose is sound. It is exposed as the "Show floor grid" button — a built-in way to *prove* the geometry in a demo.

---

## 3. Stage C — Metrology (`metrology.py`, three modes)

`FloorMetrology.analyze_room_space` returns an honest result in whichever tier the evidence supports:

| Mode | Evidence | What is reported | `is_metric_reliable` |
|------|----------|------------------|----------------------|
| `calibrated_marker` | ArUco marker | Free-area **length × width × area in cm**, error margin (placeholder 8 %); mask is **rectified to top-down** with a homography | **True** |
| `estimated_contextual` | A recognisable object of known size (door, table, chair, person…) | Rough cm/pixel from weighted priors with outlier rejection; error 25–60 %; confidence capped at 0.85; *not* perspective-corrected | False |
| `uncalibrated_relative` | Nothing | Only metric-free geometry: aspect ratio, coverage %, shape class (Square / Rectangular / Long & Narrow / L-Shaped / Irregular) | False |

Design rules (visible in the code): no public method raises; confidence and error are *always reported, never implied*; no mutable state
during analysis (thread-safe). `annotate_fit` and `rank_furniture_by_proportion` use the result to label products.

> The newer **free-space module** (§4) works on the solved pose and is preferred whenever a pose exists; metrology remains the fallback and
> supplies `room_space` to the response.

---

## 4. Stage D — Free space on the floor plane (`free_space.py`)

**Why not measure in the image?** A square metre at the camera's feet covers many times the pixels of a square metre by the far wall.
"Largest blob in pixels" is therefore nearly always the foreground, and old versions dropped furniture on the viewer's toes. Also a blob's
bounding box is not the blob (free floor is L- or crescent-shaped).

**Method** (all in metres):
1. **Resample** the free-floor mask into a **top-down occupancy grid** through the pose homography: X ∈ [−4, 4] m, Z ∈ [0.5, 8] m, **5 cm cells**.
   Cells outside the photo or beyond the horizon are *not free* (unseen ≠ empty).
2. **Safety margin**: erode by 2 cells → furniture keeps ≥ 10 cm clear on every side.
3. **Distance transform**: per cell, metres to the nearest obstacle. Its peak is the **most open point** and its value *is* the clearance
   (needs ≥ 0.25 m). Position and breathing room come from one computation.
4. **Largest free rectangle** — two ways, take the better:
   * greedy growth through the open point;
   * exact **maximal rectangle** over the whole grid (histogram-and-stack, linear per row).
   The piece is centred in the rectangle's own centre.
5. **Project back** to pixels and **snap** to the nearest genuinely free pixel (guarantees the model never stands on an obstacle due to rounding).
6. Report `width_m × depth_m`, `clearance_m`, total free m², and the **largest rectangle anywhere** (`max_width_m × max_depth_m`).
7. **Floor area**: if a true floor mask exists it is measured directly; with SegFormer (whose floor mask *is* the free mask) the hidden floor is inferred
   per column between the nearest and farthest known floor/contact cell — a **lower bound**, stated as such in the UI.

**Fit verdicts** (`fit_status`)
* `fits` — width ≤ placement rectangle width **and** depth ≤ depth (no turning: the 3-D layer draws it unturned, so a "fit that needs a quarter-turn" would be a lie).
* marker scale: otherwise `too_large`.
* assumed scale: within **+25 %** of the biggest free rectangle → `tight` (might genuinely fit), else `too_large`.

**Only measured scale may remove a product.** With a marker, every non-fitting piece is dropped (if everything is dropped, the closest are shown flagged
`oversized` rather than an empty page that reads as a failed scan). Without a marker pieces are only **ranked and labelled**.

---

## 5. Stage E — Rendering in 3D (frontend + backend cooperation)

* The backend returns `camera_pose`: orbit angles `theta/phi/radius`, `fov_deg`, `target_pixel_pct` (where on the photo the furniture stands), height, source.
* `model3dStage.js` creates a `<model-viewer>`: `field-of-view = fov_deg`; orbit locked to the solved **phi and radius** (only yaw is user-adjustable —
  the floor only lines up at the solved elevation); the layer is shifted so the model's floor point lands on the chosen floor pixel.
* Models are **rescaled offline** to real centimetres (`build_catalog.py`). With a marker they are drawn at exactly that size.
* **Comfortable preview size (estimated scale only).** A wrong camera-height guess draws every piece too big or too small, so the
  preview is clamped to **15–45 % of the photo width** with `<model-viewer>`'s `scale` (about the floor point, so perspective is unchanged).
  A note *"Preview size adjusted for viewing"* appears when this happens; dimensions, fit labels and the move/turn floor checks keep the real size.
* **Occlusion** (`depth.py`): MiDaS-small gives *relative inverse depth* (nearer = larger). Pixels nearer than the placement point (by 4 % of the depth range) and
  not floor become an RGBA cut-out of the **photo's own pixels**, drawn above the 3-D layer. So a sofa nearer the camera than the placement spot correctly covers the model.
  Depth is *only* used for this ordering decision — earlier attempts to extract the horizon or classify floor from depth were proven unidentifiable/ineffective (see the module docstring).

### 5.1 Letting the shopper move and turn the piece
The backend exports its floor geometry (`placement`: homography, view frame, camera position, the free-floor grid,
the margin). The browser repeats the server's own checks at pointer speed:
* pointer pixel → floor metres (inverse homography); re-aim `orbit = camera − target`;
* the whole footprint, turned by the current yaw and inflated by the margin, must cover only free grid cells;
* a blocked move slides along X or Z alone; an oversized piece may turn but not move until it fits;
* the floor frame of a markerless pose is a *mirror image* of glTF's, so the footprint's turn uses the detected handedness.

### 5.2 Two rendering bugs found by testing in a real browser
* `<model-viewer>` silently rejects long decimals (`75.81804206091472deg`) and fell back to an elevation of **180°** —
  every piece was drawn from beneath the floor. Values are now rounded to 3 decimals.
* It clamps the field of view to **30°** unless `min/max-field-of-view` are set, which drew furniture ~1.5× too large
  against a ~46° phone photo. Both are now set to the photo's value.
* It applies the field of view to the viewport's **narrower** side. For a portrait photo that is the width, so passing the
  vertical angle made the view 1.33× too wide and every piece **25 % too small**. Portrait photos now get the horizontal angle.

---

## 6. Worked example (explain it like this)

> "The user uploads a living-room photo with our marker on the floor. ArUco finds four corners. `solvePnP` gives the camera 1.4 m above the floor, looking
> slightly down. SegFormer labels the floor and the coffee table. We turn the floor mask into a 5 cm top-down grid, run a distance transform, and find the most open
> spot with 0.7 m clearance, inside a 1.9 m × 1.1 m free rectangle. A 220 cm sofa does not fit that rectangle, so it is marked 'Too large' and — because scale is *measured* —
> removed from the list. A 150 cm loveseat fits, so we place its GLB at that floor point; `model-viewer` renders it with the same field of view and camera angle as the photo,
> and the depth cut-out keeps the existing armchair in front of it."

---

## 7. Accuracy tiers — what you may claim

| Situation | Claim |
|-----------|-------|
| Marker present, pose reprojection ≤ 4 px | "Measured scale"; metric free-space and fit verdicts are reliable to the stated error (placeholder 8 %) |
| No marker, horizon from lines + standing objects | "Plausible, estimated scale"; good for relative sizing and ranking, not for buying a sofa to the centimetre |
| No marker, no horizon, no objects | "Relative proportions only"; level-camera guess, clearly labelled |

Unit tests exercise the maths with synthetic ground truth (known homography/camera): see [setup-and-testing.md](setup-and-testing.md).
