# AI & Machine-Learning Guide

Every model in the project, **what it does, why it was chosen, where it lives, and where it is weak**.
Be precise about the difference between *pretrained models we use*, *a model we fine-tuned*, and *classical computer vision*.

## 1. Model inventory

| # | Model / technique | Kind | Where | Used for | Runs |
|---|-------------------|------|-------|----------|------|
| 1 | **ArUco** `DICT_4X4_50` (OpenCV) | Classical CV | `services/aruco_detector.py` | Find the printed 20 cm marker → metric scale + exact camera pose | CPU, ms |
| 2 | **YOLOv8n-seg** (Ultralytics, COCO) | Pretrained CNN | `services/object_detector.py` | Detect people/chairs/sofas/etc. with outlines → size references, footprints | CPU |
| 3 | **SegFormer-B0 / ADE20K** (`nvidia/segformer-b0-finetuned-ade-512-512`) | Pretrained transformer | `cv/scene_parse.py` | Per-pixel floor / rug / furniture labels → standable floor + contact lines | CPU ≈1.6 s |
| 4 | **MiDaS-small** (`intel-isl/MiDaS`) | Pretrained depth CNN | `cv/depth.py` | Relative depth → occlusion cut-out | CPU ≈0.2 s |
| 5 | **CLIP ViT-B/32** (open_clip, `laion2b_s34b_b79k`) | Pretrained vision-language | `services/clip_service.py` | 512-d embeddings of room photo and each product → style similarity | CPU |
| 6 | **ResNet18** fine-tuned (torchvision) | **Our own training** (Colab GPU) | `services/furniture_classifier_service.py` | Classify a furniture photo into 24 subcategories | CPU |
| 7 | **Llama 4 Scout** (Hugging Face Inference Providers) | Hosted LLM (vision) | `services/huggingface_service.py` | Scene Step 1: JSON of detected entities with boxes | Cloud |
| 8 | **gpt-oss-120b** (Groq) | Hosted LLM (text) | `services/groq_service.py` | Scene Step 2: blocked/placeable zones from Step 1 JSON | Cloud |
| 9 | **Gemini Flash** (Google) | Hosted LLM (vision) | `services/gemini_service.py` | Scene Step 3: review/refine the item list | Cloud |
| 10 | Classical `RoomAnalyser`, k-means, RANSAC, LSD, distance transform | Classical CV | `services/room_analyser.py`, `services/room_style.py`, `cv/*` | Fallback masks, palette, horizon, free space | CPU |

Weights are downloaded on first use and cached by their libraries; `yolov8n*.pt` live in `backend/`.
All models are **lazy-loaded** and **non-fatal** — see [architecture.md §5](architecture.md).

## 2. Which AI is *load-bearing* and which is *advisory*?

This is the single most useful thing to be able to say in the viva.

| Load-bearing (changes what the user sees) | Advisory / supplementary |
|-------------------------------------------|--------------------------|
| ArUco, YOLO, SegFormer, MiDaS, CLIP, classical geometry | The three LLM steps (HF → Groq → Gemini) |

The geometric chain decides **where furniture goes, how big it is and whether it fits**. The LLM scene
pipeline returns structured boxes in the JSON (`scene_analysis.step1/2/3/items`) for transparency and future use, but the current
scanner UI does not use them for placement or drawing. They exist because the project started as an LLM-driven analyser
and the team measured that LLM bounding boxes are coarse (sometimes whole-image) — which is *why* the geometry-first design replaced it.

## 3. The pretrained models in detail

### 3.1 YOLOv8n-seg (object detection + segmentation)
* **What:** one-stage detector; "n" = nano (fast), "-seg" adds an instance mask → polygon outline per object.
* **Classes used:** 29 COCO room-relevant classes (person, chair, couch, bed, dining table, TV, laptop, fridge, oven, sink…) — see `ROOM_CLASSES`.
* **Confidence threshold:** 0.20 (lowered to catch furniture in clutter).
* **Why here:** gives *known-size references* (person 170 cm, fridge 175 cm…) and object footprints.
* **Limits:** COCO has no coffee table, ottoman, rug, bookshelf… — which is the reason SegFormer was added.

### 3.2 SegFormer-B0 on ADE20K (semantic segmentation)
* **What:** a transformer encoder (hierarchical, no positional embeddings) + light MLP decoder; trained on **ADE20K** (150 scene-parsing classes).
* **Why this model:** the label set contains `floor`, `rug`, `coffee table`, `ottoman`, `sofa`, `armchair`, `cushion`, `stool` — it answers
  "is this floor?" directly; B0 is the smallest variant so it is cheap on CPU.
* **How used:** `standable_mask` (floor, rug, earth, land), `contact_mask` (furniture meeting floor), `summary` for logs.
* **Limits:** B0 is the lowest-accuracy size; reflective floors, patterned rugs and dark rooms can be mislabelled; boundaries are ragged → morphological clean-up.

### 3.3 MiDaS-small (monocular depth)
* **What:** predicts **relative inverse depth** (arbitrary scale/offset per photo).
* **Why only for occlusion:** occlusion is a *comparison* ("is this pixel nearer than that one?") — a monotonic function answers it without metres.
  Two other uses were tried and rejected (horizon from depth is not identifiable; floor-vs-furniture by depth deviation does not separate). See `cv/depth.py` docstring.

### 3.4 CLIP ViT-B/32 (style similarity)
* **What:** jointly trained image and text encoders; here only the **image encoder** is used. An image → a 512-d unit vector. Two images that look stylistically alike
  have a high **cosine similarity**.
* **How:** embed the room photo and every product thumbnail (cached in `storage/clip_cache.npz`), `sims = embeddings @ room_vec`.
* **Why no training:** there is no labelled "room → best furniture" dataset. This is **transfer learning / zero-shot similarity** from a model trained on 2 billion image-text pairs.
* **Limits:** judges overall look, not fit or colour precisely → hence the extra signals in [recommendation.md](recommendation.md).

## 4. The model **we trained** — ResNet18 furniture classifier
* **Architecture:** ImageNet-pretrained ResNet18, final fully-connected layer replaced by `Linear(512 → 24)`.
* **Training:** fine-tuned (transfer learning) on **Google Colab GPU** using the project's earlier 480-photo catalog; weights saved to
  `storage/trained_model/furniture_classifier.pth`, class names to `classes.json`.
* **Input:** resize 224×224, ImageNet mean/std normalisation, softmax over 24 classes, top-3 returned.
* **Classes (24):** adirondack chairs, armchairs, bar stools, beds, chaise lounges, chest of drawers, coffee tables, credenzas, desks, dining chairs, dining tables, end tables, filing cabinets, hammocks, kitchen islands, nightstands, office chairs, patio dining sets, sectionals, sideboards, sofas, TV stands, vanities, wardrobes.
* **Endpoint:** `POST /api/classify-furniture` (503 if weights absent).
* **Be ready to say:** what loss/optimiser/epochs/validation accuracy you used — **those numbers are not stored in the repo**; pull them from the Colab notebook before the viva.
  Also: it was trained on the older photo catalog; the live catalog is now 3D renders in 26 types, so it is a standalone demonstrator, not part of the recommendation path.

## 5. The LLM scene pipeline (supplementary)

```
Step 1  Hugging Face  Llama-4-Scout-17B-16E-Instruct (vision)   image → {"objects":[{label,type,box,confidence}]}
Step 2  Groq          openai/gpt-oss-120b (text only)           Step-1 JSON → {"blocked_zones":[…], "placeable_zones":[…]}      ┐ run in
Step 3  Gemini        gemini-flash (vision)                     image + Step-1 JSON → final {"items":[{type,box,label,color_hex}]} ┘ PARALLEL
```
* Orchestrated by `ScenePipeline` (`services/scene_pipeline.py`) with a 2-thread `ThreadPoolExecutor`; wall-clock = `step1 + max(step2, step3)`.
* Each step has a **20 s budget** (`STEP_TIMEOUT_SECONDS`): free tiers can stall silently under rate limiting, so a slow step is abandoned and the pipeline falls back.
* Gemini receives an **empty** Step-2 placeholder because it runs in parallel with Groq — a deliberate latency trade-off (it is image-grounded anyway).
* **Fallback:** if Step 3 is empty, `_resolve_final_items` merges Step-1 entities + Step-2 zones.
* Prompts instruct "raw JSON only"; `json_utils.extract_json` tolerates code fences and prose.
* Provider facts (tested July 2026 on free tiers): Llama-3.2-Vision and Qwen2-VL were `model_not_supported` on the HF token; Llama-4-Scout works. The HF token needs *Inference Providers* permission.
* Models/keys are configured in `backend/.env` (`HF_*`, `GROQ_*`, `GEMINI_*`).

## 6. Legacy / unused code (so you are not surprised)

| File | Status |
|------|--------|
| `services/ai_ensemble.py` | Old parallel 3-model *text-description* ensemble — **not called** from `ImageProcessor` any more (kept, documented in `legacy/AI_ENSEMBLE_DOCS.md`) |
| `describe()` methods on the three LLM services | Used only by the ensemble and `scripts/test_ai_apis.py` |
| `services/marker_detector.py` | Superseded by `aruco_detector.py` |
| `data/catalog.py` | The 30%-milestone static catalog; now only exercised by `tests/test_30_percent.py`. The live store reads PostgreSQL |
| `rembg` in `requirements.txt` | Left over from the abandoned 2-D cut-out feature (see [ROOM_STAGING_FEASIBILITY.md](ROOM_STAGING_FEASIBILITY.md)) |

> **Not legacy:** `room_analyser.py` and `object_detector.py` are *active* (the older notes called them unused — that is outdated).

## 7. Configuration cheat-sheet (`backend/.env`)

```
GEMINI_API_KEY / GEMINI_MODEL / GEMINI_ENABLED
GROQ_API_KEY   / GROQ_MODEL   / GROQ_ENABLED          (Step-2 text model is fixed in code: openai/gpt-oss-120b)
HF_API_KEY     / HF_MODEL / HF_VISION_MODEL / HF_ENABLED
MARKER_SIZE_CM=20.0      ← must equal the physical print, or every metre is wrong
```
With no keys at all the project still runs: the scene LLM steps are skipped and everything geometric works.

## 8. Troubleshooting AI problems

| Symptom | Likely cause | Fix |
|---------|--------------|-----|
| HF returns empty / 403 | Token lacks *Inference Providers* permission | New token with that permission |
| Gemini 429 / quota 0 | Free tier exhausted | Use `gemini-flash-latest`; non-fatal, fallback merge is used |
| Groq returns unparseable JSON | `max_tokens` too low for many entities | `plan_zones` uses 2500 — raise it |
| Scene parser "unavailable" | `transformers` weights not downloaded / no internet at first run | Run once online; classical masks are used meanwhile |
| Depth "unavailable" | `torch.hub` could not download MiDaS (~114 MB) | Run once online; model then renders in front of everything |
| Furniture drawn too large/small | Wrong `MARKER_SIZE_CM`, or no marker and an unusual lens | Print marker at the configured size; include EXIF/marker |
| Scale label says "estimated" | No marker found | Place the marker flat, fully visible, > 4 % of the image diagonal |
