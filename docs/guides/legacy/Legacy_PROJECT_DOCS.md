> **LEGACY (30%-milestone era).** Superseded by [../project.md](../project.md) and the other guides in [../README.md](../README.md). Kept for history only — do not quote in the viva.

# SmartRoomMatch — Complete Project Documentation

> **FYP | COMSATS University Islamabad, Abbottabad Campus**
> **Supervisor:** Ms. Hifza Ali | **Team:** Abdullah (Lead), Aizaz Ullah (UI/UX), Zarak Khan (AI Research)
> **Last Updated:** July 2026

---

## Table of Contents

1. [Project Overview](#1-project-overview)
2. [Tech Stack](#2-tech-stack)
3. [Project Structure](#3-project-structure)
4. [Backend Architecture](#4-backend-architecture)
5. [Frontend Architecture](#5-frontend-architecture)
6. [API Reference](#6-api-reference)
7. [AI Processing Pipeline](#7-ai-processing-pipeline)
8. [Design System](#8-design-system)
9. [Setup & Running](#9-setup--running)
10. [Testing](#10-testing)
11. [Current Status (30% Milestone)](#11-current-status-30-milestone)
12. [Future Work & Roadmap](#12-future-work--roadmap)
13. [Known Issues & Limitations](#13-known-issues--limitations)
14. [Developer Notes](#14-developer-notes)

---

## 1. Project Overview

**SmartRoomMatch** is an AI-powered furniture recommendation platform. Users upload a photo of their room, and the system:

1. **Validates** the image (format, size, quality)
2. **Analyses room zones** — detects floor, walls, windows, doors, blocked areas, and placeable spaces
3. **Detects objects** using YOLOv8 — identifies existing furniture (beds, chairs, tables, etc.)
4. **Detects ArUco markers** — for reference point detection in room photos
5. **Generates AI description** via Google Gemini — optional room description
6. **Recommends furniture** from a curated catalog that fits the user's space

### Core Problem Solved

People struggle to choose furniture that fits their room in terms of size, style, and spatial layout. SmartRoomMatch uses computer vision and AI to bridge that gap by analyzing room photos and matching furniture from the catalog.

---

## 2. Tech Stack

### Backend
| Technology | Version | Purpose |
|---|---|---|
| Python | 3.11+ | Core language |
| FastAPI | 0.115.6 | REST API framework |
| Uvicorn | 0.34.0 | ASGI server |
| OpenCV | 4.10.0 | Image processing, room zone analysis |
| YOLOv8 (ultralytics) | 8.3.57 | Object detection |
| Google GenAI | 0.4.0 | Gemini AI room descriptions |
| Pillow | 11.1.0 | Image validation & integrity |
| Pydantic | 2.10.5 | Data validation & settings |
| NumPy | 2.2.1 | Array operations |
| Pytest | 8.3.4 | Unit testing |

### Frontend
| Technology | Purpose |
|---|---|
| HTML5 | Page structure (vanilla, no framework) |
| CSS3 | Styling with custom design tokens |
| JavaScript (ES Modules) | Logic, API calls, DOM manipulation |
| Plus Jakarta Sans + Inter | Typography (Google Fonts) |

### Infrastructure
| Component | Details |
|---|---|
| Frontend server | `python -m http.server 5500` |
| Backend server | `uvicorn` on port 8000 |
| Storage | Local filesystem (`storage/uploads/`, `storage/processed/`) |
| Database | None (static catalog) — MongoDB planned for 60% |

---

## 3. Project Structure

```
SmartRoomMatch/
├── PROJECT_DOCS.md              ← This file (root-level documentation)
├── README.md                    ← Quick-start README
├── .gitIgnore
│
├── backend/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py              # FastAPI app factory + lifespan
│   │   ├── config.py            # Pydantic Settings (env-driven)
│   │   ├── api/
│   │   │   ├── products.py      # GET /api/products endpoints
│   │   │   └── upload.py        # POST /api/upload (full pipeline)
│   │   ├── core/
│   │   │   ├── exceptions.py    # Custom exception hierarchy
│   │   │   └── error_handlers.py# Exception → JSON response mappers
│   │   ├── data/
│   │   │   └── catalog.py       # 17 static products, 5 categories
│   │   └── services/
│   │       ├── image_validator.py   # Format, size, integrity checks
│   │       ├── image_processor.py   # Pipeline orchestrator (main)
│   │       ├── room_analyser.py     # OpenCV room zone analysis (41KB)
│   │       ├── object_detector.py   # YOLOv8 object detection
│   │       ├── aruco_detector.py    # ArUco marker detection
│   │       ├── marker_detector.py   # Legacy marker detector
│   │       └── gemini_service.py    # Google Gemini AI description
│   ├── storage/
│   │   ├── uploads/             # Original images
│   │   └── processed/          # Annotated/processed images
│   ├── tests/                   # Unit tests
│   ├── yolov8n.pt               # YOLOv8 nano model weights (6.5MB)
│   ├── requirements.txt
│   ├── .env / .env.example
│   ├── pytest.ini
│   └── start.bat               # Windows one-click launcher
│
└── frontend/
    ├── index.html               # Home page (hero, steps, categories, products, testimonials)
    ├── config.js                # API_BASE_URL config (single source of truth)
    ├── pages/
    │   ├── products.html        # Product catalog with filters
    │   ├── scanner.html         # AI Room Scanner (upload + results)
    │   ├── about.html           # About page (mission, team)
    │   └── contact.html         # Contact form + FAQ
    ├── assets/
    │   ├── css/
    │   │   ├── main.css         # Design tokens, navbar, buttons, footer, cart
    │   │   ├── home.css         # Home page sections
    │   │   ├── products.css     # Products page + filters sidebar
    │   │   ├── scanner.css      # Scanner page + results
    │   │   ├── about.css        # About page sections
    │   │   ├── contact.css      # Contact form + FAQ
    │   │   └── store.css        # Store/alternate home styles
    │   ├── js/
    │   │   ├── api/
    │   │   │   ├── apiClient.js     # Fetch wrapper + error handling
    │   │   │   ├── productsApi.js   # Product CRUD API calls
    │   │   │   └── uploadApi.js     # Image upload API call
    │   │   ├── components/
    │   │   │   ├── navbar.js        # Shared navbar + cart drawer
    │   │   │   ├── footer.js        # Shared footer component
    │   │   │   ├── productCard.js   # Product card + add-to-cart
    │   │   │   ├── cart.js          # Cart state (localStorage)
    │   │   │   └── toast.js         # Toast notification system
    │   │   └── pages/
    │   │       ├── scannerPage.js   # Scanner page logic
    │   │       └── storePage.js     # Store page logic
    │   └── images/
    │       ├── bedroom/         # Bedroom product images
    │       ├── living_room/     # Living room product images
    │       ├── dining_room_kitchen/ # Dining product images
    │       ├── home_office/     # Office product images
    │       ├── outdoor/         # Outdoor product images
    │       └── icons/           # UI icons (open.png, close.png)
    └── abd.png                  # Team member photo
```

---

## 4. Backend Architecture

### 4.1 App Factory Pattern (`main.py`)

The backend uses FastAPI's **lifespan** pattern. All services are constructed once at startup and injected via dependency overrides:

```
create_app()
  → configure logging (console + rotating file)
  → lifespan():
      → build GeminiService (if API key present)
      → build ObjectDetector (YOLOv8)
      → build ImageProcessor (orchestrator)
      → inject via dependency_overrides
  → add CORS middleware
  → register error handlers
  → mount static file directories
  → include API routers
```

### 4.2 Services Layer

| Service | File | Responsibility |
|---|---|---|
| `ImageValidator` | `image_validator.py` | Content-type, extension, file size (≤10MB), PIL integrity, min resolution (200×200) |
| `ImageProcessor` | `image_processor.py` | **Pipeline orchestrator** — calls all services in sequence |
| `RoomAnalyser` | `room_analyser.py` | OpenCV-based room zone detection: floor, walls, windows, doors, placeable spaces, blocked zones |
| `ObjectDetector` | `object_detector.py` | YOLOv8 nano model — detects beds, chairs, tables, sofas, TVs, etc. |
| `ArucoDetector` | `aruco_detector.py` | ArUco marker detection (DICT_4X4_50) with visual overlay |
| `GeminiService` | `gemini_service.py` | Google Gemini AI — 2-3 sentence room description (optional, non-fatal) |

### 4.3 Configuration (`config.py`)

Environment-driven via Pydantic Settings (reads `.env`):

| Variable | Default | Description |
|---|---|---|
| `APP_NAME` | `RoomMatch AI` | Display name |
| `APP_VERSION` | `0.3.0` | Current version |
| `DEBUG` | `true` | Debug mode |
| `CORS_ORIGINS` | `localhost:5500` | Allowed CORS origins |
| `UPLOAD_DIR` | `storage/uploads` | Original image storage |
| `PROCESSED_DIR` | `storage/processed` | Processed image storage |
| `MAX_UPLOAD_SIZE_MB` | `10` | Max upload size |
| `ALLOWED_IMAGE_TYPES` | `jpeg, png, webp` | Accepted MIME types |
| `GEMINI_API_KEY` | AIzaSyB6iF6eN2oaS4a2-orkMszbyq-Y-7U0uG8 | Google Gemini API key |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model to use |
| `GEMINI_ENABLED` | `true` | Enable/disable Gemini |

### 4.4 Error Handling

Custom exception hierarchy in `core/exceptions.py`:
- `UnsupportedFileTypeError` — wrong file format
- `FileTooLargeError` — exceeds 10MB
- `ImageQualityError` — corrupt or too small
- `ImageProcessingError` — OpenCV failure
- `StorageError` — filesystem issues

All exceptions are caught by `error_handlers.py` and converted to structured JSON responses.

### 4.5 Product Catalog (`data/catalog.py`)

17 static products across 5 categories (no database):

| Category | Products | Price Range (PKR) |
|---|---|---|
| Living Room | 5 (Sofa, Sectional, Coffee Table, Armchair, TV Unit) | 22,000 – 1,20,000 |
| Bedroom | 4 (Bed, Wardrobe, Nightstands, Chest of Drawers) | 18,000 – 75,000 |
| Dining Room | 3 (Dining Table, Chairs, Bar Stools) | 16,000 – 65,000 |
| Office | 3 (Office Chair, Desk, Credenza) | 25,000 – 40,000 |
| Outdoor | 2 (Patio Set, Chaise Lounge) | 20,000 – 45,000 |

---

## 5. Frontend Architecture

### 5.1 Pages

| Page | File | Description |
|---|---|---|
| **Home** | `index.html` | Hero with typed animation, how-it-works steps, category cards, featured products, testimonials |
| **Products** | `pages/products.html` | Full catalog with sidebar filters (category, price range, sort, color), product grid |
| **Scanner** | `pages/scanner.html` | Drag-drop image upload, AI analysis results (original vs processed, detected objects, placeable spaces, doors) |
| **About** | `pages/about.html` | Mission section, team cards with photos |
| **Contact** | `pages/contact.html` | Contact info cards, message form, FAQ section |

### 5.2 Shared Components (JS Modules)

| Component | What it renders |
|---|---|
| `navbar.js` | Sticky navbar + cart drawer (renders on every page via `renderNavbar()`) |
| `footer.js` | Footer with navigation, categories, project info (renders via `renderFooter()`) |
| `productCard.js` | Product card HTML + add-to-cart functionality |
| `cart.js` | Cart state management (uses localStorage) |
| `toast.js` | Success/error toast notifications |

### 5.3 API Client (`api/`)

| File | Functions |
|---|---|
| `apiClient.js` | `apiFetch()` — wrapper around fetch with error handling |
| `productsApi.js` | `fetchProducts()`, `fetchCategories()`, `fetchProductById()` |
| `uploadApi.js` | `uploadImage()` — POST multipart/form-data |

### 5.4 Depth-Aware Routing

Components use a `depth` parameter (`"root"` or `"pages"`) to generate correct relative paths:
- From root: `./pages/products.html`
- From pages: `../pages/products.html`

---

## 6. API Reference

### Endpoints

| Method | URL | Description |
|---|---|---|
| `GET` | `/` | Health check → `{"status": "ok"}` |
| `GET` | `/health` | Health status |
| `GET` | `/api/products` | All products (optional `?category=` filter) |
| `GET` | `/api/products/categories` | Category name list |
| `GET` | `/api/products/{id}` | Single product by ID |
| `POST` | `/api/upload` | Upload room image → full AI pipeline |
| `GET` | `/uploads/{filename}` | Serve original uploaded image |
| `GET` | `/processed/{filename}` | Serve processed/annotated image |

### POST /api/upload Response Schema (updated Jul 2026 — sequential ScenePipeline)

```json
{
  "upload_id": "hex-uuid",
  "filename": "room.jpg",
  "original_image_url": "/uploads/uuid_original.jpg",
  "processed_image_url": "/processed/uuid_processed.jpg",
  "markers": { "found": true, "count": 1, "ids": [23] },
  "scene_analysis": {
    "step1": { "objects": [ { "label": "sofa", "type": "furniture", "box": [100, 200, 400, 300], "confidence": 0.9 } ] },
    "step2": {
      "blocked_zones": [ { "box": [100, 200, 420, 320], "label": "sofa", "reason": "existing furniture" } ],
      "placeable_zones": [ { "box": [600, 400, 300, 200], "label": "open floor", "est_area": 60000 } ]
    },
    "step3": { "items": [ { "type": "furniture", "box": [100, 200, 400, 300], "label": "sofa", "color_hex": "#8E24AA" } ] },
    "items": [ { "type": "furniture", "box": [100, 200, 400, 300], "label": "sofa", "color_hex": "#8E24AA" } ],
    "timings": { "step1_hf_seconds": 6.9, "step2_groq_seconds": 1.8, "step3_gemini_seconds": 2.4, "total_seconds": 11.1 }
  },
  "file_size_bytes": 234567,
  "message": "1 ArUco marker(s) found — IDs: [23]"
}
```

`scene_analysis.items` is the final merged list (Step 3/Gemini output, or a
Step1+Step2 fallback merge if Gemini is unavailable) — it's what gets drawn
onto `processed_image_url` by `overlay_renderer.draw_overlay()`. See `AI.md`
for the full pipeline description; this replaces the old parallel `AIEnsemble`
/ `regions` / `objects` / `ai_descriptions` fields (still described in
`AI_ENSEMBLE_DOCS.md` for historical reference — those code paths are no
longer called by `image_processor.py`).

---

## 7. AI Processing Pipeline (updated Jul 2026 — sequential ScenePipeline)

```
User uploads image
       │
       ▼
┌─ 1. VALIDATE ──────────────────────────────┐
│  • Content-type check (JPEG/PNG/WEBP)      │
│  • Extension validation                     │
│  • File size ≤ 10MB                        │
│  • PIL integrity + min 200×200 px          │
└────────────────────────────────────────────┘
       │
       ▼
┌─ 2. SAVE ORIGINAL ────────────────────────┐
│  storage/uploads/{uuid}_original.jpg       │
└────────────────────────────────────────────┘
       │
       ▼
┌─ 3. PREPROCESS (OpenCV) ──────────────────┐
│  • Resize (cap at 1280px width), no blur   │
└────────────────────────────────────────────┘
       │
       ▼
┌─ 4. ARUCO MARKER DETECTION ───────────────┐
│  • Dictionary: DICT_4X4_50                 │
│  • Draws bounding box + corner dots + ID   │
└────────────────────────────────────────────┘
       │
       ▼
┌─ 5. SCENE PIPELINE (ScenePipeline.analyze) ┐
│  Step 1 — HuggingFace vision model:         │
│    detect ALL room components (walls,       │
│    doors, windows, objects, furniture,      │
│    humans) → structured JSON with boxes.    │
│  Step 2 — Groq (llama-3.3-70b-versatile):   │
│    spatial reasoning over Step 1 JSON →     │
│    blocked_zones + placeable_zones.         │
│  Step 3 — Gemini: reviews/refines Step1+2   │
│    JSON against the image → final items[].  │
│  Each step is non-fatal — failures degrade  │
│  to an empty result and the pipeline still  │
│  completes.                                 │
└────────────────────────────────────────────┘
       │
       ▼
┌─ 6. OVERLAY RENDER + SAVE PROCESSED ──────┐
│  overlay_renderer.draw_overlay() draws      │
│  final items onto the ArUco-annotated       │
│  image → storage/processed/{uuid}_processed.jpg │
└────────────────────────────────────────────┘
       │
       ▼
   Return full JSON response (scene_analysis) to frontend
```

Legacy note: YOLO object detection, `RoomAnalyser` OpenCV zone detection, and
the parallel `AIEnsemble` text-synthesis pipeline are no longer called from
`image_processor.py` (replaced by `ScenePipeline`), but their files remain in
the repo unmodified.

---

## 8. Design System

### 8.1 Design Tokens (CSS Custom Properties)

```css
/* Colors */
--primary:       #2d6a4f    /* Forest green */
--primary-dark:  #1b4332    /* Deep green */
--primary-light: #e9f5ef    /* Mint tint */
--accent:        #d4a373    /* Warm gold */
--danger:        #ef4444    /* Error red */
--success:       #22c55e    /* Success green */

/* Typography */
--font-heading: "Plus Jakarta Sans"
--font-body:    "Inter"

/* Spacing & Radius */
--radius-sm: 6px  |  --radius-md: 10px  |  --radius-lg: 16px  |  --radius-xl: 24px

/* Shadows (layered depth) */
--shadow-sm → --shadow-md → --shadow-lg → --shadow-xl

/* Transitions */
--transition:      0.28s cubic-bezier(.4,0,.2,1)
--transition-fast: 0.15s
--transition-slow: 0.45s
```

### 8.2 Design Principles Applied

- **Glassmorphism navbar** — blurred translucent background
- **Gradient accents** — buttons, badges, avatars use subtle gradients
- **Layered shadows** — cards use multi-layer box-shadows for depth
- **Micro-animations** — hover lift effects, scale transforms, staggered card entries
- **Decorative elements** — floating background blobs, gradient divider lines, quote marks on testimonials

---

## 9. Setup & Running

### Backend

```powershell
cd backend
python -m venv venv
venv\Scripts\activate
pip install -r requirements.txt
copy .env.example .env
# Edit .env → add GEMINI_API_KEY (optional)
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

**Verify:** `http://127.0.0.1:8000` → `{"status": "ok"}`
**API Docs:** `http://127.0.0.1:8000/docs`

### Frontend

```powershell
cd frontend
python -m http.server 5500
```

**Open:** `http://localhost:5500`

---

## 10. Testing

```powershell
cd backend
venv\Scripts\activate
pytest tests/ -v
```

**Coverage:** 18 unit tests — ImageValidator (8), catalog integrity (8), MarkerDetector (2).

---

## 11. Current Status (30% Milestone)

| Task | Status |
|---|---|
| Product catalog with category filters | ✅ Done |
| Image upload with drag-drop + validation | ✅ Done |
| OpenCV preprocessing + ArUco detection | ✅ Done |
| Gemini AI room description | ✅ Done |
| YOLOv8 object detection | ✅ Done |
| Room zone analysis (floor, walls, etc.) | ✅ Done |
| Frontend — Home, Products, Scanner, About, Contact | ✅ Done |
| Cart functionality (localStorage) | ✅ Done |
| Premium UI redesign (v2.0) | ✅ Done |

**Explicitly NOT in 30% scope:** signup/auth, MongoDB, room 3D view, lighting effects, dimension estimation, recommendation engine.

---

## 12. Future Work & Roadmap

### 60% Milestone — Core AI & Data Layer

| Task | Priority | Description |
|---|---|---|
| **MongoDB Integration** | 🔴 High | Replace static catalog with MongoDB. Dynamic product CRUD. |
| **User Authentication** | 🔴 High | Signup/login with JWT. User profiles, saved scans. |
| **Recommendation Engine v1** | 🔴 High | Match room analysis output (zone sizes, detected objects, style) against product catalog. Suggest furniture that fits available spaces. |
| **Admin Dashboard** | 🟡 Medium | Add/edit/delete products. View uploaded scans. |
| **Product Detail Page** | 🟡 Medium | Individual product page with gallery, specs, related items. |
| **Scan History** | 🟡 Medium | Save past scans to user profile. Compare results. |

### 90% Milestone — Advanced Features

| Task | Priority | Description |
|---|---|---|
| **Dimension Estimation** | 🔴 High | Use ArUco markers as scale reference to estimate real-world room dimensions. Calculate furniture fitment. |
| **3D Room Visualization** | 🟡 Medium | Basic 3D room view with furniture placement preview. |
| **Style Matching AI** | 🟡 Medium | Analyse room colors/style and recommend matching furniture aesthetics. |
| **Lighting Analysis** | 🟢 Low | Detect room lighting conditions and suggest furniture colors accordingly. |
| **PWA / Mobile App** | 🟢 Low | Progressive Web App or React Native wrapper for mobile access. |

### 100% Milestone — Polish & Deployment

| Task | Priority | Description |
|---|---|---|
| **Checkout Flow** | 🔴 High | Complete purchase flow (even if demo/mock payment). |
| **Email Notifications** | 🟡 Medium | Order confirmations, scan results via email. |
| **Performance Optimization** | 🟡 Medium | Image compression, lazy loading, caching. |
| **Deployment** | 🔴 High | Deploy to cloud (AWS/GCP/Vercel). Setup CI/CD. |
| **User Testing & Feedback** | 🟡 Medium | Conduct usability tests. Iterate on UI. |
| **Documentation & Viva Prep** | 🔴 High | Final report, presentation, demo video. |

### Technical Debt to Address

| Item | Notes |
|---|---|
| Replace `python -m http.server` | Use Vite or similar build tool for frontend |
| Add frontend testing | Cypress or Playwright for E2E tests |
| Dockerize the project | Single `docker-compose up` for both services |
| Add rate limiting | Prevent API abuse on upload endpoint |
| Image CDN | Move processed images to cloud storage (S3/GCS) |
| WebSocket progress | Real-time pipeline progress instead of polling |
| Error boundary UI | Better error states on frontend when backend is down |

---

## 13. Known Issues & Limitations

| Issue | Severity | Notes |
|---|---|---|
| No database — static product catalog | Medium | Will be resolved with MongoDB at 60% |
| No authentication | Medium | Anyone can upload images and use the scanner |
| Cart is localStorage only | Low | Cart data lost on browser clear; no server-side persistence |
| CORS limited to `localhost:5500` | Low | Update `CORS_ORIGINS` in `.env` for production |
| Large room_analyser.py (41KB) | Low | Consider breaking into smaller modules |
| No image CDN | Low | Processed images stored on local disk only |
| Frontend has no build step | Low | Plain HTML/CSS/JS — no bundling, minification, or tree-shaking |
| Gemini fails silently | Info | If API key missing or quota exceeded, pipeline continues without description |

---

## 14. Developer Notes

### Key File Locations for Common Tasks

| Task | Files to Modify |
|---|---|
| Add a new product | `backend/app/data/catalog.py` |
| Add a new API endpoint | `backend/app/api/` + register in `main.py` |
| Change AI model | `backend/.env` → `GEMINI_MODEL` |
| Update room analysis logic | `backend/app/services/room_analyser.py` |
| Update object detection classes | `backend/app/services/object_detector.py` |
| Change API base URL | `frontend/config.js` |
| Modify shared styles | `frontend/assets/css/main.css` |
| Edit navbar/footer | `frontend/assets/js/components/navbar.js` / `footer.js` |
| Add a new page | Create HTML in `pages/`, CSS in `assets/css/`, link in navbar.js |

### Environment Variables (.env)

```env
GEMINI_API_KEY=your_google_gemini_api_key
GEMINI_MODEL=gemini-2.0-flash
GEMINI_ENABLED=true
DEBUG=true
LOG_LEVEL=INFO
CORS_ORIGINS=["http://localhost:5500","http://127.0.0.1:5500"]
MAX_UPLOAD_SIZE_MB=10
```

### Design System File Map

| CSS File | Scope |
|---|---|
| `main.css` | Design tokens, reset, navbar, buttons, badges, footer, cart drawer |
| `home.css` | Hero, steps, categories, featured products, testimonials |
| `products.css` | Filter sidebar, product grid, toolbar |
| `scanner.css` | Upload dropzone, pipeline progress, results display |
| `about.css` | Mission section, team grid, articles |
| `contact.css` | Contact form, info cards, FAQ |
| `store.css` | Alternate store/home page styles |

### Git Workflow Recommendation

```
main          ← stable, deployable
├── develop   ← integration branch
│   ├── feature/mongodb-integration
│   ├── feature/auth-system
│   ├── feature/recommendation-engine
│   └── fix/room-analyser-accuracy
```

---

*This document should be kept up-to-date as the project progresses through each milestone. When starting future work, read this file first to understand the full system before making changes.*
