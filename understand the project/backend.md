# SmartRoomMatch Backend Details

## Overview
The SmartRoomMatch backend is a FastAPI application that powers a sophisticated room-photo analysis pipeline. When a user uploads a photo, the backend processes it to detect scene items (walls, doors, windows, furniture, blocked zones, and placeable zones), draws them on the image, and returns structured JSON to feed the furniture-recommendation engine.

## Architecture and Design Patterns

The backend is built using several robust software engineering patterns to ensure scalability and reliability:

### 1. Sequential Relay Architecture (The ScenePipeline)
The project has evolved from a parallel "text-ensemble" design to a **Sequential 3-step structured pipeline**. This acts like a relay race where each AI model corrects or builds upon the previous one:
*   **Step 1 (Hugging Face)**: Detects raw entities (walls, doors, objects) and outputs structured JSON coordinates.
*   **Step 2 (Groq - Llama 3.3)**: Uses pure spatial reasoning over Step 1's JSON (without vision) to compute `blocked_zones` and `placeable_zones`.
*   **Step 3 (Gemini)**: Acts as the overseer. It looks at the actual image alongside the JSON from Steps 1 & 2 to correct any inaccurate boxes and output the final refined list of items.

### 2. App Factory Pattern
The application uses the App Factory pattern (`create_app()` in `main.py`). This ensures the app is configured (CORS, static mounts, error handlers) predictably before the server starts accepting requests.

### 3. Dependency Injection & Lifespan
FastAPI's `lifespan` context manager is used to initialize heavy services (like the AI models and YOLO) exactly once when the server starts. These are then injected into the API routes using FastAPI's dependency injection system (`Depends`), ensuring clean decoupling of logic.

### 4. Singleton Pattern
The `ScenePipeline` (and its underlying services) acts as a Singleton. It is constructed once during startup and reused for every incoming request, rather than being rebuilt every time, drastically improving performance.

### 5. Graceful Degradation Pattern
Every AI step is wrapped in its own `try/except` block. If a model fails (e.g., Gemini hits a rate limit), the system degrades gracefully by falling back to the data merged from previous steps (Step 1 + Step 2) instead of throwing a 500 Internal Server Error.

---

## Tech Stack & Libraries Used
*   **FastAPI (0.115.6)**: Core REST API framework, chosen for asynchronous speed and automatic OpenAPI documentation.
*   **Uvicorn (0.34.0)**: The ASGI server used to serve the FastAPI app.
*   **OpenCV (4.10.0)**: Used for fast image resizing, ArUco marker detection, and drawing the final bounding boxes.
*   **Google GenAI (0.4.0)**: Integration with Gemini models for Step 3 vision checks.
*   **Pillow (11.1.0)**: Image validation (format, dimensions, and corruption checks).
*   **Pydantic (2.10.5)**: Strict data validation and environment variable mapping (`config.py`).
*   **NumPy (2.2.1)**: Supports OpenCV array operations.

---

## Directory Map and File Responsibilities

```text
backend/
├── app/
│   ├── main.py                  # FastAPI app factory, CORS, static mounts, lifespan wiring
│   ├── config.py                # Pydantic Settings — reads backend/.env
│   ├── api/
│   │   ├── upload.py            # POST /api/upload — routes the image to the processor
│   │   └── products.py          # GET /api/products — static catalog API
│   ├── core/
│   │   ├── exceptions.py        # Custom typed exceptions
│   │   └── error_handlers.py    # Maps exceptions to JSON error responses
│   ├── services/
│   │   ├── image_processor.py   # Main Orchestrator: validates → saves → resizes → calls ScenePipeline
│   │   ├── image_validator.py   # Content-type/size/dimension checks
│   │   ├── aruco_detector.py    # ArUco marker detection (scale reference)
│   │   ├── scene_pipeline.py    # ★ The core 3-step sequential orchestrator
│   │   ├── overlay_renderer.py  # Draws final scene items onto the processed image
│   │   ├── json_utils.py        # Shared logic to parse JSON out of LLM text responses
│   │   ├── huggingface_service.py # Step 1: detect_scene()
│   │   ├── groq_service.py      # Step 2: plan_zones()
│   │   ├── gemini_service.py    # Step 3: refine_scene()
│   └── data/catalog.py          # Static product catalog data
├── storage/
│   ├── uploads/                 # Original uploaded images
│   └── processed/               # Final overlaid output images
```
*(Note: Files like `ai_ensemble.py`, `room_analyser.py`, and `object_detector.py` are kept as "Legacy" code for historical reference but are intentionally bypassed by the new ScenePipeline).*

---

## The Request Lifecycle (`POST /api/upload`)

When a user uploads an image, the backend executes these exact steps:
1. **Validate**: `ImageValidator` checks file size, extension, and integrity.
2. **Save Original**: The raw image is saved to `storage/uploads/`.
3. **Preprocess**: OpenCV decodes and resizes the image (max width 1280px).
4. **ArUco Detection**: `ArucoDetector` scans for markers and draws them if found.
5. **Save Stage Image**: A temporary image is saved for the AI to analyze.
6. **Pipeline Analysis (`ScenePipeline.analyze`)**: 
   *   Step 1 (HF) detects raw objects.
   *   Step 2 (Groq) calculates zones based on Step 1.
   *   Step 3 (Gemini) verifies and refines everything using the actual image.
7. **Render**: `overlay_renderer.py` draws the final boxes on the image and saves it to `storage/processed/`.
8. **Cleanup**: Temporary stage files are deleted, and the JSON response is returned to the frontend.

---

## Known Failure Modes & Fixes

Because of the external AI dependencies, the backend is designed to handle errors, but here are known issues to watch for:

| Symptom | Cause | Fix |
|---|---|---|
| Groq empty / model error | Old `llama-3.2-*-vision-preview` used | Update to `llama-3.3-70b-versatile` |
| HF empty / 403 | Token lacks "Inference Providers" permission | Generate a new HF token with that permission |
| Gemini empty / 429 quota 0 | `gemini-2.0-flash` on exhausted free tier | Switch to `gemini-flash-latest` |
| Step 2 JSON unparseable | `max_tokens` too low for the entities found | `plan_zones()` uses 2500 tokens — raise if truncating |
| Step 3 empty this scan | Gemini 429 Error (Rate limit) | Non-fatal. Pipeline gracefully falls back to Step 1 + Step 2 merge. |

---

## Running locally

```powershell
cd backend
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
uvicorn app.main:app --reload
```

Then `POST` an image to `http://127.0.0.1:8000/api/upload` (or via `frontend/pages/scanner.html`) and inspect `scene_analysis` (step1/step2/step3/items/timings) in the JSON response, plus the processed image at `processed_image_url`.

Quick provider smoke test (checks legacy `describe()` only, not the active pipeline's step methods):

```powershell
.\venv\Scripts\python.exe scripts\test_ai_apis.py
```
