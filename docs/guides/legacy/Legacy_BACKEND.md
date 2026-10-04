> **LEGACY (30%-milestone era).** Superseded by [../backend.md](../backend.md), [../architecture.md](../architecture.md) and [../computer-vision.md](../computer-vision.md). Kept for history only — do not quote in the viva.

# Backend Architecture — SmartRoomMatch (`code`, sequential ScenePipeline)

> Orientation doc for future work on this copy of the backend. For the
> API contract, see [api.md](./Legacy_api.md). For terse agent-facing working
> notes (model IDs, known failure modes), see [AI.md](../AI.md) — that file
> is kept up to date as the source of truth when models/pipeline order
> change; this file is the narrative/onboarding version.

---

## What this is

FastAPI backend for a room-photo analysis pipeline: upload a photo, get back
a set of detected scene items (walls/doors/windows/furniture/blocked
zones/placeable zones) drawn on the image plus structured JSON, feeding the
(future) furniture-recommendation feature.

This copy of the project has moved past a **parallel 3-model text-ensemble**
design to a **sequential 3-step structured pipeline** (HF → Groq → Gemini),
where each model corrects/builds on the previous one instead of three models
independently describing the same photo in prose.

## Directory map

```
backend/
├── app/
│   ├── main.py                  # FastAPI app, CORS, static mounts, service wiring (lifespan)
│   ├── config.py                # Pydantic Settings — reads backend/.env
│   ├── api/
│   │   ├── upload.py             # POST /api/upload — returns scene_analysis (see api.md)
│   │   └── products.py           # GET /api/products — static catalog, unrelated to AI
│   ├── core/
│   │   ├── exceptions.py         # Typed exceptions
│   │   └── error_handlers.py     # FastAPI exception handlers → JSON error responses
│   ├── services/
│   │   ├── image_processor.py    # Orchestrates validate→save→resize→ArUco→ScenePipeline
│   │   ├── image_validator.py    # Content-type/size/dimension checks
│   │   ├── aruco_detector.py     # ArUco marker detection (scale reference)
│   │   ├── scene_pipeline.py     # ★ ScenePipeline — the current 3-step orchestrator
│   │   ├── overlay_renderer.py   # Draws final scene items onto the processed image
│   │   ├── json_utils.py         # extract_json() — shared JSON-from-LLM-text parser
│   │   ├── huggingface_service.py # Step 1: detect_scene() (+ legacy describe())
│   │   ├── groq_service.py       # Step 2: plan_zones()  (+ legacy describe())
│   │   ├── gemini_service.py     # Step 3: refine_scene() (+ legacy describe())
│   │   ├── ai_ensemble.py        # LEGACY — old parallel ensemble orchestrator, not called anymore
│   │   ├── room_analyser.py      # LEGACY — OpenCV floor/wall/window/door/zone detection, not called anymore
│   │   └── object_detector.py    # LEGACY — YOLOv8 detection, not called anymore
│   └── data/catalog.py           # Static product catalog (unrelated to AI)
├── storage/
│   ├── uploads/                  # Original uploaded images
│   └── processed/                 # Final overlaid output images (+ transient *_stage files, deleted after use)
├── scripts/test_ai_apis.py       # Smoke test for legacy describe() on all 3 providers
├── requirements.txt
├── .env                           # Real secrets (gitignored)
└── .env.example                   # Template
```

**Important:** the "LEGACY" files above are intentionally still present and
working (not deleted) but are **not wired into `image_processor.py`
anymore** — don't assume editing `room_analyser.py` or `ai_ensemble.py`
affects what `/api/upload` returns today. If you need to touch the *active*
pipeline, the files to look at are `scene_pipeline.py`,
`overlay_renderer.py`, `json_utils.py`, and the three services' new
step methods (`detect_scene`, `plan_zones`, `refine_scene`).

## Request lifecycle (`POST /api/upload`)

1. **Validate** (`ImageValidator`).
2. **Save original** to `storage/uploads/{uuid}_original{ext}`.
3. **Decode + resize** (max width 1280, no blur/contrast — unlike the legacy
   pipeline, there's no separate "clean" vs "analysis" copy needed since
   YOLO isn't in this path).
4. **ArUco marker detection** (`ArucoDetector`) — draws markers if found.
5. **Save stage image** (resized + ArUco-annotated) to
   `storage/processed/{uuid}_stage{ext}` — this is the actual input every
   AI step looks at, and it's deleted after the pipeline finishes.
6. **`ScenePipeline.analyze()`** — the 3-step AI chain (see `api.md` for the
   full breakdown):
   - **Step 1 (Hugging Face)** `detect_scene()` → structured JSON of every
     wall/door/window/object/furniture/human as `{type, box, label}`.
   - **Step 2 (Groq, text-only)** `plan_zones()` → `blocked_zones` +
     `placeable_zones` computed by spatial reasoning over Step 1's JSON.
   - **Step 3 (Gemini)** `refine_scene()` → looks at the image again next to
     Step1+Step2 JSON, returns the corrected final `items` list.
   - `overlay_renderer.draw_overlay()` draws the final items onto a copy of
     the stage image, saved as the processed image.
7. If the pipeline didn't produce a processed image (e.g. it crashed before
   reaching the render step), `image_processor.py` falls back to writing the
   stage image as the processed image, so `processed_image_url` always
   resolves to *something* viewable.
8. Stage file is deleted; response is assembled (`ProcessingResult` →
   `UploadResponse` in `api/upload.py`).

Every AI step is wrapped in its own try/except inside `ScenePipeline`, logs a
warning, and substitutes a degraded/empty result — the endpoint never 500s
because of a model failure.

## Key design decisions

- **Sequential, not parallel.** The earlier design (`ai_ensemble.py`) ran
  Gemini/Groq/HuggingFace independently and merged prose descriptions with a
  4th synthesis call. The current design instead treats it as a pipeline:
  HF detects raw entities, Groq reasons spatially over them, Gemini
  vision-checks the result against the real photo. This produces structured
  drawable boxes (`items`) instead of a paragraph of text — needed once the
  next milestone (furniture placement) requires real coordinates, not prose.
- **Graceful degradation, per step.** A missing/failed Step 3 (Gemini) still
  produces a renderable (if coarser) overlay by falling back to Step1+Step2
  data (`ScenePipeline._resolve_final_items()`). A missing Step 1 means Step
  2 has nothing to reason over, so the whole thing degrades to an empty
  overlay, but still returns 200 with `scene_analysis.items: []` rather than
  erroring.
- **Legacy code kept, not deleted.** `ai_ensemble.py`, `room_analyser.py`,
  `object_detector.py` remain in the tree (and their `describe()` methods
  still work) in case the sequential approach needs to be compared against
  or partially reverted — see `scripts/test_ai_apis.py` for a quick way to
  smoke-test the legacy `describe()` calls independent of the active
  pipeline.
- **Singleton pipeline.** `ScenePipeline` (with its 3 services) is
  constructed once in `main.py`'s `lifespan()` and injected via FastAPI
  dependency override, not rebuilt per request.

## Configuration

`backend/.env` (gitignored) / `backend/.env.example` (template). See
`config.py` for the full model. Summary:

| Group | Keys |
|---|---|
| App/CORS/storage | `APP_NAME`, `DEBUG`, `CORS_ORIGINS`, `UPLOAD_DIR`, `PROCESSED_DIR`, `MAX_UPLOAD_SIZE_MB`, `ALLOWED_*` |
| Gemini (Step 3 + legacy describe) | `GEMINI_API_KEY`, `GEMINI_MODEL` (prefer `gemini-flash-latest`), `GEMINI_ENABLED` |
| Groq (Step 2 + legacy describe) | `GROQ_API_KEY`, `GROQ_MODEL` (legacy vision path only — Step 2 hardcodes `llama-3.3-70b-versatile`), `GROQ_ENABLED` |
| Hugging Face (Step 1 + legacy describe) | `HF_API_KEY`, `HF_MODEL` (legacy BLIP captioning), `HF_VISION_MODEL` (Step 1 — default `meta-llama/Llama-4-Scout-17B-16E-Instruct`), `HF_ENABLED` |
| Ensemble (legacy only) | `AI_ENSEMBLE_ENABLED` |

⚠️ **Do not confuse Groq (this project) with Grok (x.ai)** — a separate
copy of this project at `fyp\code backup\SmartRoomMatch` uses **Grok**
(x.ai) instead of Groq, in a parallel-ensemble design layered onto the
*legacy* `room_analyser.py`/OpenCV path rather than this sequential
pipeline. Different provider, different architecture — see that project's
own `api.md`/`BACKEND.md` if you're working there.

## Known failure modes (see also `AI.md`)

| Symptom | Cause | Fix |
|---|---|---|
| Groq empty / decommissioned model error | Old `llama-3.2-*-vision-preview` used somewhere | Use Llama 4 Scout / `llama-3.3-70b-versatile` |
| HF empty / 403 | Token lacks "Inference Providers" permission | New HF token with that permission enabled |
| Gemini empty / 429 quota 0 | `gemini-2.0-flash` on exhausted free tier | Switch to `gemini-flash-latest` |
| Step 2 JSON unparseable | `max_tokens` too low for the number of entities Step 1 found | `plan_zones()` uses 2500 tokens — raise if still truncating |
| Step 3 empty this scan | Gemini 429 — non-fatal | Pipeline falls back to Step1+Step2 merge; retry later |
| Frontend shows no AI results | Scanner UI not rendering `scene_analysis.items` | Check `_renderAI` in `frontend/assets/js/pages/scannerPage.js` |

## Running locally

```powershell
cd backend
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then `POST` an image to `http://127.0.0.1:8000/api/upload` (or via
`frontend/pages/scanner.html`) and inspect `scene_analysis` (step1/step2/
step3/items/timings) in the JSON response, plus the processed image at
`processed_image_url`.

Quick provider smoke test (checks legacy `describe()` only, not the active
pipeline's step methods):

```powershell
.\venv\Scripts\python.exe scripts\test_ai_apis.py
```
