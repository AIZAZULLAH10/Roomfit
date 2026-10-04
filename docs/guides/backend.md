# Backend Reference (FastAPI)

Location: `backend/`. Entry point: `app/main.py` → `app = create_app()`. Run with `uvicorn app.main:app --reload` (or `start.bat`).
Interactive API docs are generated automatically at `http://127.0.0.1:8000/docs`.

## 1. Folder map

```
backend/
├── app/
│   ├── main.py            App factory: logging, lifespan (DB + services), CORS, routers, static mounts, health
│   ├── config.py          Pydantic-settings: every setting, read from backend/.env
│   ├── api/               HTTP routes
│   │   ├── products.py      store catalog: list/search/filter, categories, subcategories, colours
│   │   ├── upload.py        POST /api/upload — the scan (response models for every field)
│   │   ├── orders.py        guest checkout, payment info, order lookup by phone
│   │   ├── admin.py         login, stats, orders, payments, products, analytics, reviews moderation
│   │   ├── reviews.py       product reviews + home-page featured reviews
│   │   ├── feedback.py      good/bad votes on recommendations
│   │   ├── events.py        analytics beacons (views/clicks/searches/visits)
│   │   └── classify.py      POST /api/classify-furniture (ResNet18)
│   ├── services/          business logic and ML wrappers (see §3)
│   ├── cv/                geometry & vision maths (see computer-vision.md)
│   ├── db/                models.py, session.py, seed.py
│   ├── data/              furniture_types.py, colors.py, catalog.py (legacy)
│   ├── security/          admin_auth.py
│   └── core/              exceptions.py, error_handlers.py
├── scripts/               build_catalog, render_thumbnails_browser, set_stock, verify_metrology, test_ai_apis  (+ debug/)
├── storage/               runtime data (uploads, processed, products, cutouts, trained_model, clip_cache.npz, catalog_manifest.json)
├── tests/                 pytest suite
├── logs/app.log           rotating log (5 MB × 3)
├── requirements.txt · pytest.ini · .env / .env.example · start.bat
└── yolov8n.pt · yolov8n-seg.pt
```

## 2. Start-up (`create_app` → `lifespan`)

1. **Logging** — console + rotating file `logs/app.log`.
2. **Database** — `Base.metadata.create_all`, then `ensure_dimension_columns()` / `ensure_order_columns()` (lightweight "migrations" that `ALTER TABLE ADD COLUMN` on older databases). Failure is logged, not fatal.
3. **LLM services** — Gemini, Groq, Hugging Face are each built only if enabled *and* keyed; failure of one never stops the others.
4. **`ScenePipeline`** — built if at least one LLM service exists.
5. **Recommendation engine** — `ClipService` + `RecommendationService`; `ensure_catalog_embeddings()` loads the cache or builds it (1–2 min on CPU the first time).
6. **`ImageProcessor`** — receives validator, ArUco detector, scene pipeline, recommender and `FloorMetrology(marker_size_cm)`. Internally it also owns `CameraPoseEstimator`, `ObjectDetector` (YOLOv8n-seg), `RoomAnalyser`, `DepthEstimator`, `SceneParser` (the last two lazy-load).
7. **Classifier** — `FurnitureClassifierService` if weights exist, else the endpoint answers 503.
8. **Dependency overrides** — `app.dependency_overrides[get_image_processor]` / `[get_classifier_service]` inject the real objects into routes.

Static mounts: `/uploads`, `/processed`, `/product-images`. Health: `GET /` and `GET /health`.

## 3. Services

| File | Role |
|------|------|
| `image_processor.py` | **The conductor** of the scan (≈650 lines). Order of operations in [architecture.md §3.2](architecture.md). |
| `image_validator.py` | MIME type, extension, size (≤ `MAX_UPLOAD_SIZE_MB`, default 10), non-empty, decodable (PIL `verify`). Raises typed errors. |
| `aruco_detector.py` | `cv2.aruco.ArucoDetector`, `DICT_4X4_50`; draws corners/IDs; returns `MarkerResult(found, count, ids, corners)`. |
| `object_detector.py` | YOLOv8n-seg wrapper; `DetectedObject(label, confidence, x,y,w,h, polygon)`. Lazy-loaded. |
| `room_analyser.py` | Classical floor/wall/window/door/placeable/blocked detection and overlay drawing. |
| `scene_pipeline.py` | HF → (Groq ∥ Gemini) with 20 s timeouts and fallbacks. |
| `huggingface_service.py`, `groq_service.py`, `gemini_service.py` | One method per pipeline step (`detect_scene`, `plan_zones`, `refine_scene`) — all return `{}` on failure, never raise. Plus legacy `describe()`. |
| `json_utils.py` | `extract_json()` — robustly pulls a JSON object out of LLM text. |
| `overlay_renderer.py` | Draws LLM items onto an image (output is currently discarded by the processor). |
| `clip_service.py` | CLIP ViT-B/32 embeddings (single + batched, unit-normalised). |
| `recommendation_service.py` | Ranking engine — [recommendation.md](recommendation.md). |
| `room_style.py` | Palette, luminance, warmth, colour/lighting scores and the compatibility gate. |
| `furniture_classifier_service.py` | Fine-tuned ResNet18. |
| `scene_cache.py` | Keeps the last 8 scans' photo + depth (float16) in memory so `POST /api/occlusion` can recut the occlusion layer after the shopper moves a piece. |
| `mailer.py` | SMTP e-mails: order confirmation, status update, payment update. Best-effort; returns `True/False`. |
| `ai_ensemble.py`, `marker_detector.py` | Legacy, unused by the pipeline. |

## 4. Computer-vision modules (`app/cv/`)
`camera_pose.py` (≈1,000 lines), `metrology.py` (≈1,200), `free_space.py`, `scene_parse.py`, `depth.py`, `floor_debug.py`, `glb_geometry.py`, `glb_io.py`.
All follow one rule: **never raise** — failure returns `None` and the caller degrades. Explained in [computer-vision.md](computer-vision.md).
`glb_geometry.py` / `glb_io.py` are a dependency-free glTF/GLB reader/writer (bounding boxes from accessor min/max, scene scaling, material repair) used by the catalog build.

## 5. Configuration (`config.py`, `.env`)

| Group | Keys |
|-------|------|
| App | `DEBUG`, `LOG_LEVEL`, `CORS_ORIGINS` |
| Database | `DATABASE_URL` (PostgreSQL/psycopg2) |
| Storage | `UPLOAD_DIR`, `PROCESSED_DIR`, `MAX_UPLOAD_SIZE_MB`, allowed types/extensions |
| AI | `GEMINI_*`, `GROQ_*`, `HF_*`, `AI_ENSEMBLE_ENABLED` (legacy flag) |
| Metrology | `MARKER_SIZE_CM` (20.0) |
| Email | `MAIL_ENABLED`, `SMTP_HOST/PORT/USER/PASSWORD`, `SMTP_USE_TLS/SSL`, `MAIL_FROM`, `MAIL_FROM_NAME` |
| Payments | `NAYAPAY_NUMBER`, `NAYAPAY_ACCOUNT_NAME` (empty ⇒ option hidden) |
| Admin | `ADMIN_PASSWORD` (empty ⇒ admin disabled), `ADMIN_TOKEN_SECRET` |

## 6. Error handling

* Typed hierarchy in `core/exceptions.py`: `AppError` → `ValidationError` (422: `UnsupportedFileTypeError`, `FileTooLargeError`, `ImageQualityError`), `NotFoundError` (404), storage/processing errors (500).
* `core/error_handlers.py` converts them to one **error envelope**: `{"error": {"code", "message", "details"}}`; unknown exceptions → 500 `internal_error` (logged with stack trace, generic message to client).
* FastAPI's own `HTTPException` / request-validation errors use `{"detail": …}`; the frontend `apiClient.js` understands all three shapes.

## 7. Security & integrity details

* **Admin auth** (`security/admin_auth.py`): password compared with `hmac.compare_digest`; token = `base64url(payload).base64url(HMAC-SHA256)` with `iat/exp/jti`, TTL 8 h, verified before parsing; `require_admin` dependency on every route except login; 503 when unconfigured.
* **Checkout** (`api/orders.py`): Pydantic validators (name ≥ 2, address ≥ 10, phone ≥ 10 digits, valid email); NayaPay requires a 6–40 char transaction reference, **unique per order** (409 on reuse); product rows locked `FOR UPDATE`; 409 when out of stock/hidden; stock decremented in the same transaction; email after commit.
* **Order state machine** (`admin.py`): `pending → confirmed|cancelled`, `confirmed → shipped|cancelled`, `shipped → delivered`; delivered/cancelled final. NayaPay orders cannot be *confirmed* until payment is marked `paid`. Cancelling restores stock under row locks (cannot double-credit). Payment: `awaiting → paid|rejected`, `rejected → paid`.
* **Reviews**: rating 1–5, text caps, whitespace collapse, 3/hour/client (in-memory), duplicate text blocked, admin hide/delete; averages computed from rows, never invented.
* **Feedback**: vote ∈ {−1, 0, 1}, product must exist, one row per (scan, product).
* **Events**: fixed `kind` set, text truncated, referrer reduced to a bare host, failures swallowed (204 always).
* **Search**: terms ANDed across name/category/subcategory (also with underscores replaced), single letters ignored, length-capped.

## 8. Scripts (`backend/scripts/`)

| Script | Purpose |
|--------|---------|
| `build_catalog.py` | Folder of raw `.glb` → renamed, rescaled-to-real-size meshes in `frontend/assets/models/` + `storage/catalog_manifest.json` |
| `render_thumbnails_browser.py` | Playwright/Chrome screenshots every model in the real `<model-viewer>` → `frontend/assets/thumbnails/` (needs the frontend server on :5500) |
| `set_stock.py` | Set opening stock (`--show`, `--all N`, `--missing N`, `--type sofas=4`, `--id 35=6`, `--csv file`) |
| `verify_metrology.py` | Synthetic ground-truth checks for the metrology maths (+ real-image run) |
| `test_ai_apis.py` | Smoke test of LLM keys/quotas (legacy `describe()`) |
| `e2e_scanner_placement.py` | Browser check (Edge) of a real scan + the Rotate/Move/Reset controls; needs both servers running |
| `debug/` | One-off investigation scripts for window/door/floor detection — **not tests** |

Details of the catalog pipeline: [database.md](database.md).
