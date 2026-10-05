# Setup, Running & Testing

Tested layout: Windows 11, Python 3.12, PostgreSQL, a modern Chrome/Edge. Run commands from the folders shown.

## 1. Prerequisites
* **Python 3.12** and **PostgreSQL** (any recent version)
* ~5 GB free disk (PyTorch, models, 151 `.glb` files of tens of MB each)
* Internet on the **first** run (model downloads: CLIP, SegFormer, MiDaS, YOLO) and for the `<model-viewer>` CDN script
* Optional: API keys for Gemini / Groq / Hugging Face (only for the supplementary scene LLM steps)

## 2. Database
```sql
CREATE USER smartroommatch_app WITH PASSWORD 'choose-a-password';
CREATE DATABASE smartroommatch OWNER smartroommatch_app;
```

## 3. Backend
```powershell
cd backend
python -m venv venv
.\venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env        # then edit .env
```
Edit `.env` at minimum:
```
DATABASE_URL=postgresql+psycopg2://smartroommatch_app:choose-a-password@127.0.0.1:5432/smartroommatch
MARKER_SIZE_CM=20.0
ADMIN_PASSWORD=pick-a-password          # empty = admin disabled
# optional: GEMINI_API_KEY / GROQ_API_KEY / HF_API_KEY, SMTP_*, NAYAPAY_*
```

### Load the catalog (first time only)
```powershell
python -m app.db.seed                       # tables + products from storage/catalog_manifest.json
python -m scripts.set_stock --all 10        # opening stock (0 = cannot be bought or recommended!)
```
To add new 3D models: drop `.glb` files in the right `frontend/assets/images/<Type>/` folder, then
`python -m scripts.build_catalog` → start the frontend server → `python -m scripts.render_thumbnails_browser --missing` → `python -m app.db.seed`.
(Requires `playwright install chromium` once.) Details: [database.md](database.md).

### Start the API
```powershell
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000      # or double-click start.bat
```
Open `http://127.0.0.1:8000/docs`. First start builds the CLIP catalog embeddings (1–2 minutes) and writes `storage/clip_cache.npz`.

## 4. Frontend
```powershell
cd frontend
python dev_server.py            # http://127.0.0.1:5500  (no-cache)
```
Open `http://127.0.0.1:5500`. CORS only allows `localhost:5500` / `127.0.0.1:5500`; the API address is in `frontend/config.js`.

## 5. The ArUco marker (for exact scale)
Dictionary **`DICT_4X4_50`**. Generate and print one (any ID; the demo used 23):
```python
import cv2
d = cv2.aruco.getPredefinedDictionary(cv2.aruco.DICT_4X4_50)
cv2.imwrite("marker23.png", cv2.aruco.generateImageMarker(d, 23, 800))
```
**Print it so the black square measures exactly 20 cm** (`MARKER_SIZE_CM`), keep a white border, lay it **flat on the floor**, fully visible, not curled.
If you print a different size, change `MARKER_SIZE_CM` in `.env` — a wrong value scales every measurement.

Photo tips: whole floor in frame, bright even light, hold the phone steady, avoid people/pets, keep the marker ≥ ~4 % of the image diagonal.

## 6. Demo / smoke test
1. `http://127.0.0.1:8000/health` → `{"status":"healthy"}`
2. Store loads products; open a product → "View in 3D".
3. Scanner: pick Room → Type → Budget, upload a room photo (with and without the marker for contrast), Analyze.
4. Expect: room readout tiles, 3D model on the floor, fit chips, "Show floor grid".
5. Add to cart → checkout (COD) → order appears at `/pages/admin.html` after signing in.

## 7. Automated tests
```powershell
cd backend
.\venv\Scripts\Activate.ps1
pytest                # uses pytest.ini (testpaths = tests, asyncio_mode = auto)
```
Current result: **112 collected, 111 pass, 1 fails** (the stale test below).

| File | Tests | Covers |
|------|-------|--------|
| `tests/test_camera_pose.py` | 59 (parametrised) | PnP recovers a **known** camera position; the browser's re-aim maths reproduces the server's orbit; the camera-centred view frame; marker→world rotation validity; camera-below-floor rejection (two-fold ambiguity); malformed/far inputs return `None`; assumed pose (distance vs row, bearing, horizon clamps); upright filter (lying person ignored); horizon from lines (one-point, corner, clutter, blank, resolution); camera-height estimation; lens/EXIF logic |
| `tests/test_free_space.py` | 24 | Occupancy grid, placement away from obstacles, clearance in real metres, area in m² (not pixels), largest rectangle, `fits`, `fit_status` (fits/tight/too_large, marker vs assumed tolerance), the exported placement grid, marker-scene floor coverage |
| `tests/test_occlusion_refresh.py` | 5 | Scan cache (LRU), occlusion recut after a move |
| `tests/test_30_percent.py` | 24 | Image validator rules, static (legacy) catalog integrity, ArUco detector on blank image, RoomAnalyser smoke tests |

The geometry tests build **synthetic rooms with a known pose**, so the expected answer is known in metres and asserted, not eyeballed — a strong point to make.

**Known failing test:** `test_30_percent.py::TestImageValidator::test_rejects_too_small_image` expects a 50×50 image to be rejected, but the validator no longer enforces a minimum
resolution. The test is stale (the behaviour changed), not the validator broken. Either delete the test or re-add a minimum-size check — decide before the viva so the suite is fully green.

**Browser check of the scanner** (both servers running; uses the Edge built into Windows):
```powershell
python scripts/e2e_scanner_placement.py storage/uploads/<room photo>.jpg --out shots
```
Scans a room, then checks the viewer really uses the solved camera, that Rotate/Move/Reset work, that moves refresh occlusion, and that there are no console errors. Screenshots go to `shots/`.

**Other checks**
* `python scripts/verify_metrology.py --synthetic` — synthetic ground-truth checks for the metrology maths.
* `python scripts/test_ai_apis.py` — are the LLM keys/quotas alive.
* `scripts/debug/*.py` are investigation scripts (not tests); run them from `backend/`.

## 8. Troubleshooting

| Problem | Fix |
|---------|-----|
| Store is empty | Database not seeded → `python -m app.db.seed`; check `DATABASE_URL`; see log `logs/app.log` |
| Scanner returns no recommendations | Stock is 0 (`set_stock`), or filters too narrow, or every piece clashed with the room (the UI says which) |
| Scanner very slow first time | Model downloads and CLIP cache building; later scans are faster |
| 3D model does not appear | No internet for the CDN script; no `camera_pose`; check the browser console |
| Furniture looks too big/small | No marker (estimated scale), wrong `MARKER_SIZE_CM`, or unusual lens |
| `Admin access is not configured` (503) | Set `ADMIN_PASSWORD` in `.env`, restart |
| Browser shows old code | Use `dev_server.py` (no-store), hard-refresh |
| CORS error | Open the site from `127.0.0.1:5500` or `localhost:5500` |
| Thumbnail script says server down | Start `frontend/dev_server.py` first |
