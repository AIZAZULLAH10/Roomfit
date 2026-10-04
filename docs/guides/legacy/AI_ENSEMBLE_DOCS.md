# SmartRoomMatch — AI Ensemble System Documentation

> **Multi-Model AI Architecture for Accurate Room Analysis**
> **Last Updated:** July 2026
>
> ⚠️ **SUPERSEDED (Jul 2026):** `image_processor.py` no longer calls the parallel
> `AIEnsemble` described in this document. It has been replaced by a **sequential**
> 3-step pipeline (`ScenePipeline` — Step1 HuggingFace → Step2 Groq → Step3 Gemini)
> that returns structured JSON zones/boxes instead of free-text descriptions.
> See [../AI.md](../AI.md) for the current architecture and `scene_pipeline.py` for the
> implementation. This document is kept for historical reference — `ai_ensemble.py`,
> `gemini_service.py::describe()`, `groq_service.py::describe()`, and
> `huggingface_service.py::describe()` still exist and work as documented below,
> they're just not wired into the upload pipeline anymore.

---

## Table of Contents

1. [Overview](#1-overview)
2. [Why Multi-Model AI?](#2-why-multi-model-ai)
3. [AI Models Used](#3-ai-models-used)
4. [Architecture & Data Flow](#4-architecture--data-flow)
5. [API Keys & Configuration](#5-api-keys--configuration)
6. [API Response Structure](#6-api-response-structure)
7. [Ensemble Synthesis Logic](#7-ensemble-synthesis-logic)
8. [File Structure](#8-file-structure)
9. [Error Handling & Fallbacks](#9-error-handling--fallbacks)
10. [Free Tier Limits](#10-free-tier-limits)

---

## 1. Overview

SmartRoomMatch uses a **Multi-AI Ensemble** approach to generate room descriptions. Instead of relying on a single AI model, the system sends each uploaded room image to **three different AI vision models simultaneously**, collects their individual analyses, and then **synthesizes** them into one highly accurate, combined description.

This technique is inspired by the concept of **ensemble learning** in machine learning, where combining multiple models produces better results than any single model alone.

### Models in the Ensemble

| # | Model | Provider | API | Cost |
|---|---|---|---|---|
| 1 | **Gemini Flash Latest** | Google | Google GenAI SDK | Free |
| 2 | **Llama 4 Scout 17B** | Meta (via Groq) | Groq Cloud API | Free |
| 3 | **BLIP image captioning** | Salesforce (via HuggingFace) | HF Inference Providers | Free |

---

## 2. Why Multi-Model AI?

### The Problem with Single-Model Approach

A single AI model can:
- **Hallucinate** — describe objects that don't exist in the image
- **Miss details** — fail to notice furniture in dark corners or reflections
- **Be biased** — certain models are better at detecting certain styles

### How the Ensemble Solves This

| Technique | Description |
|---|---|
| **Cross-Validation** | If 2 out of 3 models agree on a detail, it's likely correct |
| **Detail Merging** | One model may notice a chair that another missed |
| **Hallucination Filtering** | If only 1 model mentions something, the synthesizer can deprioritize it |
| **Richer Output** | The combined description is more detailed than any single response |

### Example

| Model | Individual Output |
|---|---|
| Gemini | *"A modern bedroom with a wooden bed and a large window."* |
| Groq | *"A minimalist room with a bed on the left and a desk on the right."* |
| HuggingFace | *"A bedroom with natural light, a bed, and a small chair."* |
| **Combined** | *"A modern, minimalist bedroom featuring natural light from a large window. A wooden bed is positioned on the left, with a desk on the right and a small chair nearby."* |

---

## 3. AI Models Used

### 3.1 Google Gemini 2.0 Flash

| Property | Value |
|---|---|
| **Provider** | Google DeepMind |
| **Model ID** | `gemini-flash-latest` |
| **Type** | Multimodal (text + vision) |
| **Strengths** | Fast, accurate room style detection, good color palette identification |
| **SDK** | `google-genai` (Python) |
| **API Key Format** | `AIzaSy...` |
| **How to Get Key** | [Google AI Studio](https://aistudio.google.com/) → Get API Key |

**Steps to get API Key:**
1. Go to [aistudio.google.com](https://aistudio.google.com/)
2. Sign in with your Google account
3. Click **"Get API Key"** in the left sidebar
4. Click **"Create API Key"**
5. Copy the key (starts with `AIzaSy...`)

### 3.2 Groq — Llama 4 Scout Vision

| Property | Value |
|---|---|
| **Provider** | Meta (hosted on Groq Cloud) |
| **Model ID** | `meta-llama/llama-4-scout-17b-16e-instruct` |
| **Type** | Multimodal (text + vision) |
| **Strengths** | Extremely fast inference, detailed spatial awareness, good at furniture positioning |
| **SDK** | `groq` (Python) |
| **API Key Format** | `gsk_...` |
| **How to Get Key** | [console.groq.com](https://console.groq.com) → API Keys |

> **Note:** `llama-3.2-90b-vision-preview` was decommissioned in April 2025. Always use Llama 4 Scout.

**Steps to get API Key:**
1. Go to [console.groq.com](https://console.groq.com)
2. Sign in with Google or GitHub
3. Click **"API Keys"** in the left sidebar
4. Click **"Create API Key"**
5. Name it (e.g., `SmartRoomMatch`)
6. Copy the key (starts with `gsk_...`)

### 3.3 Hugging Face — BLIP-2 (Salesforce)

| Property | Value |
|---|---|
| **Provider** | Salesforce (hosted on HuggingFace) |
| **Model ID** | `Salesforce/blip-image-captioning-base` |
| **Type** | Image-to-Text captioning |
| **Strengths** | Concise, factual descriptions; less prone to hallucination |
| **SDK** | `huggingface_hub` (Python) |
| **API Key Format** | `hf_...` |
| **How to Get Key** | [huggingface.co](https://huggingface.co) → Settings → Access Tokens |

> **Important:** Create a token with **"Make calls to the Inference Providers"** enabled, or HF calls return 403.

**Steps to get API Key:**
1. Go to [huggingface.co](https://huggingface.co) and create a free account
2. Click your **Profile Picture** → **Settings**
3. Click **"Access Tokens"** in the left menu
4. Click **"Create new token"**
5. Select **Read** access, name it, and create
6. Copy the token (starts with `hf_...`)

---

## 4. Architecture & Data Flow

```
User uploads room photo
        │
        ▼
┌─ STEPS 1-7: Existing Pipeline ──────────────┐
│  Validate → Save → Preprocess → YOLO →       │
│  Room Zones → ArUco → Save Processed          │
└──────────────────────────────────────────────┘
        │
        ▼
┌─ STEP 8: AI ENSEMBLE ───────────────────────┐
│                                              │
│  ┌──────────┐  ┌──────────┐  ┌───────────┐  │
│  │  Gemini   │  │   Groq   │  │ HuggingFace│ │
│  │  2.0      │  │  Llama   │  │  BLIP-2    │ │
│  │  Flash    │  │  3.2 90B │  │  OPT-2.7B  │ │
│  └─────┬────┘  └─────┬────┘  └──────┬─────┘ │
│        │             │              │        │
│        ▼             ▼              ▼        │
│  ┌─────────────────────────────────────────┐ │
│  │     ThreadPoolExecutor (parallel)       │ │
│  │     All 3 run at the SAME TIME          │ │
│  └──────────────────┬──────────────────────┘ │
│                     │                        │
│                     ▼                        │
│  ┌─────────────────────────────────────────┐ │
│  │         SYNTHESIZER                     │ │
│  │  Takes all 3 descriptions and merges    │ │
│  │  them into ONE accurate description     │ │
│  │  using Groq text model (llama-3.3-70b)  │ │
│  └──────────────────┬──────────────────────┘ │
│                     │                        │
└─────────────────────┼────────────────────────┘
                      │
                      ▼
              JSON API Response
        (individual + combined descriptions)
```

### Parallel Execution

All three AI models are called **simultaneously** using Python's `ThreadPoolExecutor` with 3 worker threads. This means the total time is roughly equal to the **slowest** model, not the sum of all three.

| Scenario | Single Model | 3 Models (Sequential) | 3 Models (Parallel) |
|---|---|---|---|
| Time | ~3 sec | ~9 sec | ~3-4 sec |

---

## 5. API Keys & Configuration

### Environment Variables (`.env`)

```env
# ── Gemini ─────────────────────────────────────────
GEMINI_API_KEY=your_gemini_api_key_here
GEMINI_MODEL=gemini-flash-latest
GEMINI_ENABLED=true

# ── Groq (Llama 4 Scout Vision — free tier) ────────────
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL=meta-llama/llama-4-scout-17b-16e-instruct
GROQ_ENABLED=true

# ── Hugging Face (Inference Providers) ─────────────────
HF_API_KEY=your_huggingface_token_here
HF_MODEL=Salesforce/blip-image-captioning-base
HF_ENABLED=true

# ── AI Ensemble ────────────────────────────────────
AI_ENSEMBLE_ENABLED=true
```

### Pydantic Settings (`config.py`)

All values are read from `.env` automatically via Pydantic Settings:

| Setting | Type | Default | Description |
|---|---|---|---|
| `GEMINI_API_KEY` | str | `""` | Google Gemini API key |
| `GEMINI_MODEL` | str | `gemini-flash-latest` | Gemini model name |
| `GEMINI_ENABLED` | bool | `true` | Enable/disable Gemini |
| `GROQ_API_KEY` | str | `""` | Groq Cloud API key |
| `GROQ_MODEL` | str | `meta-llama/llama-4-scout-17b-16e-instruct` | Groq vision model |
| `GROQ_ENABLED` | bool | `true` | Enable/disable Groq |
| `HF_API_KEY` | str | `""` | HuggingFace access token |
| `HF_MODEL` | str | `Salesforce/blip-image-captioning-base` | HF captioning model |
| `HF_ENABLED` | bool | `true` | Enable/disable HuggingFace |
| `AI_ENSEMBLE_ENABLED` | bool | `true` | Enable/disable ensemble synthesis |

### Disabling Individual Models

Set `*_ENABLED=false` in `.env` to disable any model:

```env
GROQ_ENABLED=false       # Disable Groq, use only Gemini + HuggingFace
HF_ENABLED=false         # Disable HuggingFace, use only Gemini + Groq
AI_ENSEMBLE_ENABLED=false # Disable ensemble entirely, use Gemini-only
```

---

## 6. API Response Structure

### POST `/api/upload` — Updated Response

The upload response now includes an `ai_descriptions` object with all individual and combined results:

```json
{
  "upload_id": "abc123...",
  "filename": "room.jpg",
  "original_image_url": "/uploads/abc123_original.jpg",
  "processed_image_url": "/processed/abc123_processed.jpg",
  "markers": { "found": false, "count": 0, "ids": [] },
  "regions": { "..." },
  "objects": { "..." },
  "ai_descriptions": {
    "gemini": "A spacious living room with modern furniture, large windows letting in natural light, and a neutral color palette dominated by beige and white tones.",
    "groq": "This is a contemporary living room featuring a large L-shaped sectional sofa in light grey positioned against the left wall. A glass coffee table sits in the center, and floor-to-ceiling windows span the far wall.",
    "huggingface": "a living room with a couch and a coffee table",
    "combined": "A spacious, contemporary living room with a neutral beige and white color palette. A large L-shaped sectional sofa in light grey is positioned against the left wall, with a glass coffee table in the center. Floor-to-ceiling windows along the far wall provide abundant natural light.",
    "models_used": ["gemini", "groq", "huggingface"],
    "model_count": 3
  },
  "gemini_description": "A spacious, contemporary living room...",
  "file_size_bytes": 234567,
  "message": "No ArUco markers detected."
}
```

### Response Fields Explained

| Field | Type | Description |
|---|---|---|
| `ai_descriptions.gemini` | string | Raw description from Google Gemini |
| `ai_descriptions.groq` | string | Raw description from Groq/Llama Vision |
| `ai_descriptions.huggingface` | string | Raw description from BLIP-2 |
| `ai_descriptions.combined` | string | **Synthesized** description from all models |
| `ai_descriptions.models_used` | string[] | Which models responded successfully |
| `ai_descriptions.model_count` | int | Number of models that contributed |
| `gemini_description` | string | Backward-compatible field (returns combined or Gemini) |

---

## 7. Ensemble Synthesis Logic

### Step-by-Step Process

1. **Parallel Dispatch** — Image sent to all 3 APIs via `ThreadPoolExecutor(max_workers=3)`
2. **Timeout** — Each model has a 30-second timeout; failures are non-fatal
3. **Collection** — Results gathered from all models that responded
4. **Synthesis Decision**:
   - **0 models responded** → empty description
   - **1 model responded** → use its output directly (no synthesis needed)
   - **2-3 models responded** → run the synthesizer

### Synthesizer Prompt

The synthesizer uses a text-only model (Groq `llama-3.3-70b-versatile`) with this prompt:

```
You are an expert interior designer. Below are descriptions of the same room
from {count} different AI vision models. Each model may have noticed different
details or made different observations.

Your task:
1. Combine all descriptions into ONE accurate, detailed, cohesive description.
2. Keep ONLY details that at least one model confidently mentions.
3. If models disagree on something, go with the majority or the most specific one.
4. Write 3-4 sentences. Be specific about furniture types, positions, colors, and room style.
5. Do NOT add anything that none of the models mentioned.
```

### Synthesizer Fallback Chain

| Priority | Method | When Used |
|---|---|---|
| 1st | Groq text model (`llama-3.3-70b-versatile`) | Default — fastest |
| 2nd | Gemini (`gemini-2.0-flash`) | If Groq synthesis fails |
| 3rd | Simple concatenation | If both Groq and Gemini synthesis fail |

---

## 8. File Structure

```
backend/app/services/
├── gemini_service.py       # Google Gemini Vision integration
├── groq_service.py         # Groq / Llama 3.2 Vision integration
├── huggingface_service.py  # HuggingFace / BLIP-2 integration
├── ai_ensemble.py          # Orchestrator — parallel execution + synthesis
└── image_processor.py      # Pipeline calls ensemble at step 8
```

### Service Interface

All three AI services follow the same interface pattern:

```python
class ServiceName:
    def __init__(self, api_key: str, model: str) -> None: ...
    def describe(self, image_path: str) -> str: ...
```

- `describe()` takes a file path and returns a plain-text description
- Returns empty string `""` on any failure (never raises)
- Callers treat empty string as "not available"

### Key Classes

| Class | File | Responsibility |
|---|---|---|
| `GeminiService` | `gemini_service.py` | Google GenAI SDK call |
| `GroqService` | `groq_service.py` | Groq SDK call with base64 image |
| `HuggingFaceService` | `huggingface_service.py` | HF Inference API call |
| `AIEnsemble` | `ai_ensemble.py` | Parallel dispatch + synthesis |
| `EnsembleResult` | `ai_ensemble.py` | Dataclass holding all results |

---

## 9. Error Handling & Fallbacks

The entire AI pipeline is **non-fatal**. If all 3 models fail, the rest of the pipeline (YOLO detection, room zones, ArUco) still works perfectly.

### Fallback Chain

```
AI_ENSEMBLE_ENABLED=true + at least 1 service available
    → Use AIEnsemble (parallel + synthesis)

AI_ENSEMBLE_ENABLED=false + GEMINI_ENABLED=true
    → Use Gemini-only (original behavior)

All services unavailable
    → gemini_description = "" (empty)
    → Pipeline continues without AI description
```

### Per-Model Error Handling

| Scenario | Behavior |
|---|---|
| API key missing/invalid | Service skipped at startup, logged as `[SKIP]` |
| API call times out (>30s) | That model returns `""`, others still used |
| API returns error | Caught silently, logged as warning |
| Rate limit hit | Returns `""`, pipeline continues |
| All models fail | Combined description is empty, everything else works |

---

## 10. Free Tier Limits

### Google Gemini

| Limit | Value |
|---|---|
| Requests per minute | 15 |
| Requests per day | 1,500 |
| Tokens per minute | 1,000,000 |
| Cost | **$0 (free)** |

### Groq Cloud

| Limit | Value |
|---|---|
| Requests per minute | 30 |
| Requests per day | 14,400 |
| Tokens per minute | 7,000 |
| Cost | **$0 (free)** |

### Hugging Face Inference API

| Limit | Value |
|---|---|
| Rate limit | ~30 requests/min (varies by model) |
| Compute quota | Shared (may queue during high traffic) |
| Cost | **$0 (free)** |

> **Note:** These limits are more than sufficient for development and demo purposes. For production deployment, consider upgrading to paid tiers.

### Python Dependencies

| Package | Version | Purpose |
|---|---|---|
| `google-genai` | 0.4.0 | Google Gemini SDK |
| `groq` | ≥0.12.0 | Groq Cloud SDK |
| `huggingface_hub` | ≥0.25.0 | HuggingFace Inference Client |

Install all with:
```bash
pip install google-genai groq huggingface_hub
```

---

*This document covers the AI Ensemble system integrated into SmartRoomMatch. For the full project documentation, see [PROJECT_DOCS.md](./Legacy_PROJECT_DOCS.md).*
