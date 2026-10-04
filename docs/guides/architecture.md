# Architecture

## 1. System at a glance

```
┌──────────────────────────── Browser (static site, port 5500) ────────────────────────────┐
│  index / products / product-detail / scanner / checkout / track-order / admin / about     │
│  Vanilla ES modules  ·  <model-viewer> for 3D  ·  cart + theme in localStorage            │
└───────────────────────────────────────┬──────────────────────────────────────────────────┘
                                        │ fetch() JSON / multipart      (CORS: 5500 → 8000)
┌───────────────────────────────────────▼──────────────────────────────────────────────────┐
│                           FastAPI backend (port 8000)                                     │
│  api/ (routes)  →  services/ (business logic)  →  cv/ (geometry)  →  db/ (SQLAlchemy)    │
│  security/ (admin token)   core/ (typed errors)   data/ (catalog rules)                   │
└───────┬───────────────────────┬──────────────────────────┬───────────────────────────────┘
        │                       │                          │
   PostgreSQL            Local ML models            Optional cloud LLMs
 products, orders,   YOLOv8-seg · SegFormer ·      Hugging Face · Groq · Gemini
 reviews, feedback,  MiDaS · CLIP · ResNet18       (free tier, non-fatal)
 events
        │
   storage/  uploads · processed · products · clip_cache.npz · trained_model · catalog_manifest.json
```

The frontend and backend are **separate processes** that talk only over HTTP/JSON. The frontend is
plain static files — any web server works (`frontend/dev_server.py` is a no-cache dev server).

## 2. Layering inside the backend

| Layer | Folder | Responsibility | Rule |
|-------|--------|----------------|------|
| Routes | `app/api/` | Validate input, call services, shape the response (Pydantic models) | No business logic |
| Services | `app/services/` | Orchestration and ML wrappers (`ImageProcessor`, `RecommendationService`, `ClipService`…) | One responsibility each |
| Geometry | `app/cv/` | Pure computer-vision/maths: pose, free space, metrology, depth, scene parsing | **Never raise** — return `None`/fallback |
| Data | `app/db/`, `app/data/` | Tables, session, seeding; type/price/colour rules | — |
| Cross-cutting | `app/core/`, `app/security/`, `app/config.py` | Errors, admin auth, settings | — |

## 3. The two main flows

### 3.1 Shopping flow
`products.html` → `GET /api/products` (+ search/filters) → `product-detail.html` (3D viewer, reviews)
→ cart (browser `localStorage`) → `checkout.html` → `POST /api/orders` → confirmation email →
`track-order.html` (`GET /api/orders/by-phone/{phone}`).

### 3.2 Scan flow (the core of the project)
`scanner.html` → `POST /api/upload` (photo + room/type/budget/colour) → `ImageProcessor.process()`:

```
 1  Validate         type, extension, size ≤10 MB, decodable image
 2  Save original    storage/uploads/<id>_original.<ext>
 3  Decode + resize  OpenCV, longest side capped (width ≤ 1280 px)
 4  ArUco            detect marker corners (DICT_4X4_50)
 5  YOLOv8n-seg      objects + outlines (people, chairs, sofas, doors-as-priors…)
 6  RoomAnalyser     classical CV: floor/walls/windows/doors/placeable/blocked (fallback masks)
 7  LLM scene steps  HF → (Groq ∥ Gemini)        ← supplementary, returned as data
 8  SegFormer-ADE20K per-pixel "floor / rug / sofa / table…" → standable floor mask + contact lines
 9  Metrology        marker → exact cm; objects → rough cm; else relative geometry only
10  Horizon + height vanishing point from room lines → camera height from standing objects
11  Lens             EXIF 35 mm-equivalent focal length, else assumed FOV
12  Camera pose      marker → solvePnP (measured)  |  no marker → assumed pose from horizon
13  Free space       resample floor into a top-down metre grid → distance transform → best spot + rectangle
14  Re-pose          aim the pose at the chosen spot (cheap second pass)
15  Room style       palette (k-means in Lab), luminance, warmth
16  Recommend        CLIP + colour + lighting + space (+ feedback) → hard filters → fit labels
17  Occlusion        MiDaS depth → cut-out of whatever is nearer than the placement spot (depth cached for recuts)
17b Placement frame  floor homography + free grid exported so the browser can move the piece safely
18  Debug grid       1 m grid drawn on the solved floor
19  Respond          JSON: recommendations, camera_pose, free_space, room_space, room_style, URLs
```
The browser then places a `<model-viewer>` over the photo using `camera_pose`, lays the
occlusion PNG on top, and (with the Rotate/Move toggles) lets the shopper turn and move the piece —
checked locally against the same free-floor grid, with `POST /api/occlusion` recutting the layer after a move. Full detail in [computer-vision.md](computer-vision.md).

## 4. Design patterns and engineering decisions (and why)

| Decision | Why it was made |
|----------|-----------------|
| **App factory + lifespan** (`create_app()` in `main.py`) | Heavy models/services are built once at startup and injected through FastAPI `Depends`/`dependency_overrides`; routes stay thin and testable. |
| **Graceful degradation everywhere** | Every ML/AI step is non-fatal. No GPU weights, no API key, rate-limited LLM, no marker → the scan still completes at a lower accuracy tier and *says so*. |
| **Three-tier calibration** (marker / contextual / relative) | The honest answer to "how big is it?" depends on evidence. The system never reports precision it does not have; each result carries `calibration_mode`, `is_metric_reliable`, error margin and warnings. |
| **Geometry first, LLM second** | Early versions asked LLMs to draw boxes. Boxes are neither metric nor reliable. Placement now comes from segmentation + camera geometry; LLM output is advisory. |
| **Measure on the floor plane, not in the image** | Perspective makes pixel area meaningless (foreground dominates). Everything (free space, fit, clearance) is computed on a top-down grid in metres. |
| **Filters vs scores** | The shopper's own choices (type, price, colour) are *hard filters*; style/colour/light/space are *scores*. A strong CLIP match must not override "under Rs. 150,000". |
| **Measured scale may remove; estimated scale may only label** | Deleting a product because of a *guessed* size would be wrong. Only marker-measured scale hides oversized pieces; estimated scale ranks and warns. |
| **Lazy model loading** | CLIP, SegFormer, MiDaS and YOLO load on first use so start-up and tests are fast and a missing model does not crash the server. |
| **Transactional stock** | `SELECT … FOR UPDATE` row locks in checkout so two buyers cannot both take the last unit; stock is decremented in the same transaction as the order row. |
| **Email after commit** | The order is the record. A dead SMTP server cannot undo a sale (`email_sent=false` is reported instead). |
| **Admin = off, not open** | No `ADMIN_PASSWORD` → every admin route answers 503. HMAC-signed, expiring token; no session table. |
| **Server-defined state machines** | Order/payment transitions are encoded on the server (`TRANSITIONS`), and the UI only shows the buttons the server allows. |
| **Public endpoints are bounded** | Reviews rate-limited per client, feedback one row per (scan, product), events validated and stripped to bare hosts. |
| **Static 3D catalog + offline build** | Heavy mesh processing happens offline (`scripts/build_catalog.py`); seeding is a cheap DB insert. |

## 5. Failure behaviour (what happens when X is missing)

| Missing / failing | Result |
|-------------------|--------|
| ArUco marker | Assumed pose from horizon/height priors; labelled "estimated"; no product removed for size |
| Horizon from lines | Falls back to object-derived horizon, then to a level camera |
| SegFormer model | Classical `RoomAnalyser` masks are used |
| MiDaS model | No occlusion layer; model is simply drawn in front |
| YOLO | Scan continues with fewer references |
| Any LLM key / quota | That step returns empty; fallback merge or empty `step*` in the response |
| CLIP / recommender | Scan still returns room analysis; recommendations empty or plain catalog fallback |
| PostgreSQL down | Start-up logs a warning; store/orders routes fail with 500 until it is back |
| SMTP unset | Orders still save; `email_sent=false` |

## 6. Security summary

* Uploads validated (MIME, extension, size, decodability); stored under random UUID names.
* Admin: constant-time password comparison, HMAC-SHA256 token with expiry, bearer dependency on all admin routes.
* Reviews/feedback/events: validated, bounded and rate-limited; all user text is escaped by the frontend before rendering.
* Secrets only in `backend/.env` (git-ignored); `.env.example` documents every key.
* CORS limited to the frontend origins.
* Known gaps (be ready to name them): in-memory rate limiter resets on restart; the admin password is a single shared secret; product images uploaded through the dashboard are not content-scanned.
