# AI.md — Agent Self-Reference for SmartRoomMatch

> Internal working notes for the AI coding agent. Read this before changing scan/AI pipeline code.
> Last updated: July 2026

---

## What this project is

**SmartRoomMatch** — FYP furniture recommendation platform.
User uploads a room photo → CV + AI analyse the room → (later) recommend furniture that fits.

Team: Abdullah (Lead), Aizaz (UI/UX), Zarak (AI Research)
Supervisor: Ms. Hifza Ali | COMSATS Abbottabad

---

## Critical architecture (do not break)

### Upload pipeline (`POST /api/upload`) — PARALLEL scene pipeline (Jul 2026)

```
Validate → Save original → Resize (clean image)
  → ArUco markers
  → Save stage image (resized + ArUco)
  → ScenePipeline.analyze():
      Step 1 — HuggingFace vision model: detect ALL room components
               (walls, doors, windows, objects, furniture, humans) as
               structured JSON with pixel boxes.
               [Step 1 finishes first — Step 2 needs its JSON]
      Step 2 (Groq) ║ Step 3 (Gemini) — run in PARALLEL:
        Step 2 — Groq text model (llama-3.3-70b-versatile): spatial
                 reasoning over Step 1's JSON → blocked_zones + placeable_zones.
        Step 3 — Gemini: reviews Step1 JSON + image, returns final {items:[...]} list.
                 (receives empty step2 placeholder — Gemini is image-grounded).
      Wall-clock: step1 + max(step2, step3)  vs old: step1 + step2 + step3
      → overlay_renderer.draw_overlay() draws final items onto processed image.
```

Orchestrator: `backend/app/services/image_processor.py`
Pipeline orchestrator: `backend/app/services/scene_pipeline.py` (`ScenePipeline.analyze()`)
Overlay renderer: `backend/app/services/overlay_renderer.py`
Shared JSON extraction helper: `backend/app/services/json_utils.py` (`extract_json()`)
Wiring: `backend/app/main.py` (lifespan builds `ScenePipeline` once)

The old parallel 3-model "AI Ensemble" text-description pipeline
(`ai_ensemble.py`, `RoomAnalyser` zone detection, YOLO object detection)
is **no longer called** from `image_processor.py` but the files are kept
intact (not deleted) — only the wiring changed.

### Three AI models (Step2 + Step3 run in PARALLEL after Step1)

| Step | Service | File | Config keys | Method | Role | Parallel? |
|---|---|---|---|---|---|---|
| 1 | HuggingFace | `huggingface_service.py` | `HF_API_KEY`, `HF_VISION_MODEL` | `detect_scene()` | Structured entity detection (walls/doors/windows/objects/furniture/humans) | Solo (Step2 depends on it) |
| 2 | Groq | `groq_service.py` | `GROQ_API_KEY` (uses `llama-3.3-70b-versatile`, hardcoded) | `plan_zones()` | Spatial reasoning → blocked/placeable zones | **Parallel with Step3** |
| 3 | Gemini | `gemini_service.py` | `GEMINI_API_KEY`, `GEMINI_MODEL` | `refine_scene()` | Review/refine → final items list | **Parallel with Step2** |

**HF_VISION_MODEL tested (Jul 2026, free Inference Providers tier on this project's token):**
- `meta-llama/Llama-3.2-11B-Vision-Instruct` → `model_not_supported` (no enabled provider)
- `Qwen/Qwen2-VL-7B-Instruct` → `model_not_supported` (no enabled provider)
- `meta-llama/Llama-4-Scout-17B-16E-Instruct` → **works** — set as the default

All three new step methods (`detect_scene`, `plan_zones`, `refine_scene`) **must** return `{}`
(or a degraded default) on failure — never raise. Each step in `ScenePipeline.analyze()` is
non-fatal; failures are logged and substituted with an empty result so the pipeline always
completes and produces a renderable (possibly partial) overlay.

The original `describe()` methods on all three services (used by the old `ai_ensemble.py`)
are untouched and still return `""` on failure.

### Expected working models (as of July 2026)

| Provider | Model ID | Notes |
|---|---|---|
| Gemini | `gemini-flash-latest` | Prefer over `gemini-2.0-flash` (often free-tier quota 0) |
| Groq vision | `meta-llama/llama-4-scout-17b-16e-instruct` | **NOT** `llama-3.2-90b-vision-preview` (decommissioned Apr 2025) |
| Groq text (synthesis) | `llama-3.3-70b-versatile` | Used in `AIEnsemble._synthesize` |
| HuggingFace | `Salesforce/blip-image-captioning-base` | Token needs **Inference Providers** permission |

### Accuracy fixes applied (Jul 2026)

1. Updated dead/quota-blocked model IDs (Groq + Gemini).
2. Ensemble prompts receive YOLO + zone context to reduce hallucination.
3. Placeable zones always carve out YOLO object footprints (even small boxes).
4. YOLO confidence raised to 0.28 + tiny-box filter.
5. Scanner UI shows combined AI description, per-model details, and zone stats.

### HuggingFace token requirement

If HF returns empty / 403: create a new token at https://huggingface.co/settings/tokens
with **"Make calls to the Inference Providers"** enabled, then set `HF_API_KEY` in `.env`.

---

## Frontend scanner

- Page: `frontend/pages/scanner.html`
- Logic: `frontend/assets/js/pages/scannerPage.js`
- Must render: `scene_analysis.items` (walls/doors/windows/furniture/blocked/placeable),
  Step 1 detected objects/furniture/humans, Step 2/3 pipeline status + timings,
  zone stats derived from item types, original vs processed (overlaid) images
- API base: `frontend/config.js` / hardcoded `http://127.0.0.1:8000` in scanner

---

## Accuracy hotspots — LEGACY pipeline (YOLO / RoomAnalyser / AIEnsemble, not called from image_processor.py anymore, kept for reference)

1. **YOLO** runs on **clean** (unblurred) image — keep it that way.
2. **RoomAnalyser** receives YOLO `object_boxes` to mark blocked footprints — placeable zones must exclude those.
3. **Groq model ID** must stay current or ensemble loses spatial detail → worse combined description.
4. **HF caption model** must actually respond; empty HF weakens ensemble consensus.
5. `ImageProcessor._build_cv_context()` feeds detections into ensemble prompts.

## Accuracy hotspots — CURRENT sequential ScenePipeline

1. Frontend must render `scene_analysis.items` — otherwise users think AI failed.
2. HF `detect_scene()` boxes are only as accurate as the vision model's spatial grounding
   (Llama 4 Scout has been observed returning coarse/whole-image boxes) — Step 3 (Gemini)
   is meant to correct this, so a Gemini outage degrades box accuracy, not pipeline completion.
3. Groq `plan_zones()` needs enough `max_tokens` (2500) to avoid truncated/unparseable JSON
   when many entities are detected in Step 1.
4. If Step 3 (Gemini) fails/quota-exhausts, `ScenePipeline._resolve_final_items()` falls back
   to a raw merge of Step 1 entities + Step 2 zones — still renders an overlay, just unrefined.

### Room analyser file
`backend/app/services/room_analyser.py` (v4 strict structural zones)
- Floor / wall / window / door / placeable / blocked
- **Walls / windows / doors use STRICT acceptance** — prefer empty over false positives
- Walls: low edge density + homogeneity; left/right band fallback; subtract door/window overlap
- Windows: brightness + local wall contrast ≥ 25; no loose edge fallback
- Doors: floor connection + vertical frames; broad HSV / rectangle fallbacks removed
- Placeable uses occupancy mask + blocked zones from windows/doors/YOLO boxes

### Object detector
`backend/app/services/object_detector.py`
- YOLOv8n, `CONF_THRESHOLD = 0.28`
- `ROOM_CLASSES` filters COCO classes relevant to rooms

---

## Config

File: `backend/.env` (not committed). Template: `backend/.env.example`

Required for full ensemble:
```
GEMINI_ENABLED=true + GEMINI_API_KEY
GROQ_ENABLED=true + GROQ_API_KEY
HF_ENABLED=true + HF_API_KEY
AI_ENSEMBLE_ENABLED=true
```

Docs (human-facing):
- `PROJECT_DOCS.md` — full system
- `AI_ENSEMBLE_DOCS.md` — ensemble design
- `README.md` — 30% milestone quick start

---

## Known failure modes

| Symptom | Likely cause | Fix |
|---|---|---|
| Groq empty / decommissioned error | Old `llama-3.2-*-vision-preview` | Switch to Llama 4 Scout model ID |
| HF empty / 403 | Token lacks Inference Providers permission | New HF token with that permission |
| Gemini empty / 429 quota 0 | Old `gemini-2.0-flash` on exhausted free tier | Use `gemini-flash-latest` |
| Step 2 (Groq) JSON unparseable | `max_tokens` too low for entity count | `plan_zones()` uses 2500 tokens — raise further if still truncating |
| Step 3 (Gemini) empty this scan | 429 quota exhausted (free tier) | Non-fatal — pipeline falls back to Step1+Step2 merge; retry later |
| UI missing AI text | scannerPage not rendering `scene_analysis` | AI card in scanner.html + `_renderAI` in scannerPage.js |

---

## How to verify the AI services

`scripts/test_ai_apis.py` still checks the original `describe()` methods (legacy path) on
Gemini/Groq/HuggingFace — useful as a quick key/quota smoke test:

```powershell
.\venv\Scripts\python.exe scripts\test_ai_apis.py
```

To verify the new sequential pipeline end-to-end, hit `POST /api/upload` after starting
uvicorn and inspect `scene_analysis` (step1/step2/step3/items/timings) in the JSON response.

---

## Coding rules for this agent

- Prefer fixing accuracy in services over rewriting the whole pipeline.
- Keep AI failures non-fatal.
- Do not commit `.env` or API keys.
- Update this file when model IDs or pipeline order change.
- Conventional commits for GitLab (`fix:`, `feat:`, etc.).

---

## Quick file map

| Task | File |
|---|---|
| Sequential pipeline orchestration | `backend/app/services/scene_pipeline.py` |
| Gemini / Groq / HF step methods | `*_service.py` in same folder (`refine_scene`, `plan_zones`, `detect_scene`) |
| Overlay drawing | `overlay_renderer.py` |
| Shared JSON extraction | `json_utils.py` |
| Pipeline order | `image_processor.py` |
| Startup wiring | `main.py` |
| Upload response schema | `api/upload.py` |
| Scanner UI results | `scannerPage.js` + `scanner.html` |
| Env defaults | `config.py` + `.env` |
| API smoke test (legacy `describe()`) | `scripts/test_ai_apis.py` |
| Legacy — unused, kept intact | `ai_ensemble.py`, `room_analyser.py`, `object_detector.py` |
