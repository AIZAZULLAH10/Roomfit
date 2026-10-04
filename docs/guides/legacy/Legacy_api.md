> **LEGACY (30%-milestone era).** Superseded by [../API.md](../API.md). Kept for history only.

# API Documentation — SmartRoomMatch (`code`, sequential ScenePipeline)

> Covers the current (July 2026) sequential HF → Groq → Gemini pipeline.
> For deeper background/history, see [AI.md](../AI.md) (agent working notes),
> [AI_ENSEMBLE_DOCS.md](./AI_ENSEMBLE_DOCS.md) (superseded parallel-ensemble
> design, kept for reference), and [BACKEND.md](./Legacy_BACKEND.md) for full
> backend architecture.

---

## `POST /api/upload`

Uploads a room photo and runs it through ArUco marker detection plus the
sequential 3-step AI scene pipeline.

**Request:** `multipart/form-data`, field `file` (jpeg/png/webp).

**Response 200** — `UploadResponse` (see `backend/app/api/upload.py`):

```json
{
  "upload_id": "329e7a1e...",
  "filename": "room.jpg",
  "original_image_url": "/uploads/329e7a1e..._original.jpg",
  "processed_image_url": "/processed/329e7a1e..._processed.jpg",
  "markers": { "found": false, "count": 0, "ids": [] },
  "scene_analysis": {
    "step1": { "objects": [ { "type": "window", "box": [262, 0, 359, 386], "label": "window" } ] },
    "step2": { "blocked_zones": [ { "box": [0, 400, 300, 720], "label": "in front of window" } ],
               "placeable_zones": [ { "box": [400, 400, 900, 720], "label": "open floor" } ] },
    "step3": { "items": [ { "type": "window", "box": [262, 0, 359, 386], "label": "window", "color_hex": "#00CED1" } ] },
    "items": [ { "type": "window", "box": [262, 0, 359, 386], "label": "window", "color_hex": "#00CED1" } ],
    "timings": { "step1_hf_seconds": 1.2, "step2_groq_seconds": 0.6, "step3_gemini_seconds": 1.8, "total_seconds": 3.6 }
  },
  "file_size_bytes": 234567,
  "message": "No ArUco markers detected."
}
```

| Field | Meaning |
|---|---|
| `scene_analysis.step1` | Raw Hugging Face output — every detected entity (wall/door/window/object/furniture/human) as `{type, box:[x,y,w,h], label}` |
| `scene_analysis.step2` | Raw Groq output — `blocked_zones` / `placeable_zones` computed from Step 1 |
| `scene_analysis.step3` | Raw Gemini output — reviewed/refined `items` list |
| `scene_analysis.items` | **The list actually drawn on `processed_image_url`.** Prefers Step 3's items; if Gemini failed/returned nothing usable, falls back to a raw merge of Step 1 objects + Step 2 zones (see `ScenePipeline._resolve_final_items()`) |
| `scene_analysis.timings` | Per-step wall-clock seconds — useful for spotting which provider is slow/timing out |

Note: this response shape (`scene_analysis`) **replaced** the older
`regions` + `objects` + `gemini_description` shape used by the
parallel-ensemble design. If you're looking at frontend code or docs that
reference `regions.floor_detected` etc., that's the legacy contract —
not what this endpoint returns today.

---

## The sequential 3-step pipeline

Unlike a parallel ensemble (call all models at once, merge independent
opinions), this pipeline is a **relay** — each model's output is the next
model's input, so later steps can correct earlier ones against the actual
image.

```
Step 1 — Hugging Face (vision-language model)
  detect_scene(image_path, width, height) -> {"objects": [{type, box, label}, ...]}
  Detects every wall/door/window/object/furniture/human as structured JSON
  with pixel-coordinate boxes. Coarse — spatial grounding on this model is
  known to sometimes return whole-image-ish boxes (see AI.md).
        │
        ▼
Step 2 — Groq (llama-3.3-70b-versatile, TEXT model — no vision here)
  plan_zones(step1_json, width, height) -> {"blocked_zones": [...], "placeable_zones": [...]}
  Pure spatial reasoning over Step 1's JSON: given these entities, where
  should furniture NOT go (blocked) and where CAN it go (placeable)?
        │
        ▼
Step 3 — Gemini (vision + text)
  refine_scene(image_path, step1_json, step2_json, width, height) -> {"items": [...]}
  Looks at the actual image again alongside Step1+Step2's JSON, corrects
  inaccurate boxes/labels, and returns the final authoritative items list.
        │
        ▼
overlay_renderer.draw_overlay(resized_image_path, final_items, processed_image_path)
  Draws the final items (with per-type colors, see _TYPE_COLOR_HEX in
  scene_pipeline.py) onto the processed image.
```

Orchestrated by `ScenePipeline.analyze()` in
`backend/app/services/scene_pipeline.py`. Every step is independently
non-fatal — a failure logs a warning and substitutes an empty/degraded
result so the pipeline always finishes and always renders *something*.

### Fallback chain

| Failure | Effect |
|---|---|
| Step 1 (HF) fails/empty | `step1 = {"objects": []}` — Step 2 gets nothing to reason over |
| Step 2 (Groq) fails/empty | `step2 = {"blocked_zones": [], "placeable_zones": []}` |
| Step 3 (Gemini) fails/empty | `_resolve_final_items()` falls back to a raw merge of Step 1 objects + Step 2 zones — still renders, just unrefined and coarser |
| All three fail | `items = []` — overlay render draws nothing, but the endpoint still returns 200 with empty data, not a 500 |

### Provider/model reference

| Step | Provider | Model | Config keys |
|---|---|---|---|
| 1 | Hugging Face | `HF_VISION_MODEL` (default `meta-llama/Llama-4-Scout-17B-16E-Instruct` — see `AI.md` for which models were tested and failed) | `HF_API_KEY`, `HF_VISION_MODEL` |
| 2 | **Groq** (not Grok — see note below) | `llama-3.3-70b-versatile` (hardcoded in `groq_service.py`, text-only) | `GROQ_API_KEY` |
| 3 | Gemini | `gemini-flash-latest` (prefer over `gemini-2.0-flash`, which hits free-tier quota 0) | `GEMINI_API_KEY`, `GEMINI_MODEL` |

> **Groq vs Grok — do not confuse:** this project uses **Groq**, the LPU
> inference company serving open models (Llama here) via `console.groq.com`.
> It is unrelated to **Grok**, x.ai's own model — a different copy of this
> project (`fyp\code backup\SmartRoomMatch`) uses Grok(x.ai) instead, in a
> parallel-ensemble design rather than this sequential one. See that
> project's own `api.md` if you're working there.

---

## Legacy endpoint shape (superseded, not returned anymore)

The original parallel "AI Ensemble" design (still present in the codebase
as `ai_ensemble.py`, `room_analyser.py`, `object_detector.py`, but **not
called** from `image_processor.py` anymore) used to return `regions`
(floor/wall/window/door/placeable/blocked from OpenCV + YOLO `objects` +
`gemini_description`/`ai_descriptions`). See `AI_ENSEMBLE_DOCS.md` for that
design in full — kept for historical reference only.
