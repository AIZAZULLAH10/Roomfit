# SmartRoomMatch — Project Overview

**Final Year Project — COMSATS University Islamabad, Abbottabad Campus**
**Supervisor:** Ms. Hifza Ali
**Team (as listed on the About page):** Abdullah — Frontend & UI · Aizaz Ullah — Backend · Zarak Khan — AI Engineering
*(Older notes listed the roles differently; confirm the final wording with your team before the viva.)*

---

## 1. The problem

Buying furniture online is a gamble. A shopper cannot tell whether a sofa will **fit**, whether its
**colour** will suit the room, or how it will **look** in their own space. Showrooms show furniture in
staged rooms, not the customer's. Returns of oversized or mismatched furniture are expensive and
slow — especially where delivery logistics are hard.

## 2. The solution

SmartRoomMatch is a furniture store with a **room scanner**:

1. The shopper picks a **room type**, a **furniture type** and a **budget** (colour optional).
2. They upload **one photo** of their room (optionally with a printed **ArUco marker** on the floor).
3. The system **understands the room**: floor, what stands on it, free space, light and colours.
4. It **measures the free floor in metres** (exactly with a marker, approximately without).
5. It **recommends pieces** that suit the style, colour and light *and* physically fit — and
   shows each one as a **3D model standing on the shopper's real floor**, correctly scaled,
   with a "Fits / Tight fit / Too large" label.
6. They can rate recommendations (good/bad), add to cart, and **check out as a guest**.
7. An **admin dashboard** manages orders, payments, stock, products, reviews and analytics.

## 3. Objectives (what the project set out to achieve)

| # | Objective | Delivered by |
|---|-----------|--------------|
| 1 | Analyse a room photo automatically | YOLOv8-seg, SegFormer (ADE20K), OpenCV room analyser |
| 2 | Measure usable space | ArUco + PnP camera pose, floor homography, metric occupancy grid |
| 3 | Recommend suitable furniture | CLIP embeddings + colour/lighting/space scoring + feedback learning |
| 4 | Visualise furniture in the room | 3D `.glb` models rendered over the photo with the solved camera, plus depth occlusion |
| 5 | Provide a complete store | Catalog, search/filters, product pages, cart, guest checkout, order tracking |
| 6 | Operate the store | Admin dashboard: orders, payments, stock, catalog, reviews, analytics |

## 4. Feature list

**Shopper side**
* Store: category tabs, search, price/colour filters, sort, product detail with 3D viewer, related products
* Reviews (1–5★, comments, spam limits), home-page testimonials built from real reviews
* Cart (persisted in the browser), 4-step guest checkout, Cash on Delivery or NayaPay transfer
* Order tracking by phone number, order-confirmation emails
* Dark / light theme
* **Room Scanner** — the headline feature (see [computer-vision.md](computer-vision.md))

**Scanner outputs**
* Room readout: visible floor m², free m², occupied m², largest piece that fits (W×D cm), room light, palette
* 3D preview of the top recommendations on the user's floor, rotate left/right/reset
* Fit label per piece and an optional **floor-grid debug view** (1 m grid on the solved floor)
* Depth-based **occlusion** so existing furniture can stand in front of the placed model
* Good/bad **feedback** that changes future rankings

**Admin side**
* Password login → signed expiring token (no user table, by design)
* Orders with enforced status flow, payment verification for NayaPay, notification emails
* Catalog: add/hide/delete products, +/- stock · Reviews moderation · Analytics (clicks, searches, referrers)

## 5. Technology stack

| Layer | Technology |
|-------|-----------|
| Backend | Python 3.12, **FastAPI**, Uvicorn, Pydantic v2, SQLAlchemy 2 |
| Database | **PostgreSQL** (psycopg2), JSONB for order items, ARRAY for tags |
| Computer vision | **OpenCV** (ArUco, PnP, LSD lines, k-means, morphology), NumPy |
| ML models | YOLOv8n-seg (Ultralytics), SegFormer-B0 (HF Transformers), MiDaS-small (torch hub), **CLIP ViT-B/32** (open_clip), ResNet18 (torchvision, fine-tuned) |
| LLM APIs | Hugging Face (Llama 4 Scout), Groq (gpt-oss-120b), Google Gemini — optional, non-fatal |
| Frontend | Vanilla **HTML/CSS/JavaScript (ES modules)**, Google `<model-viewer>` for 3D, no framework |
| Tooling | Playwright (headless Chrome, thumbnails), pytest, Colab (classifier training) |

## 6. How it is organised

```
SmartRoomMatch/
├── backend/   FastAPI app, CV/ML modules, DB, scripts, tests
├── frontend/  Static website (HTML/CSS/JS) + 3D assets
└── docs/      guides/ (these files) and reports/ (thesis, summaries)
```
Details: [architecture.md](architecture.md), [backend.md](backend.md), [frontend.md](frontend.md).

## 7. Project history (git)

`folders → assets → 30% milestone (static catalog, upload, ArUco, Gemini)` →
`PostgreSQL, orders/checkout, CLIP recommendations, custom classifier` →
`admin panel, reviews/feedback, 3D catalog, camera pose / free-space / segmentation / depth modules`.
The project grew from an *LLM-description* prototype into a *geometry-first* system — see §9.

## 8. Current status

Complete and working end to end: store, checkout, admin, scanner, 3D placement, recommendations.
Things deliberately *not* done are listed in §9 — know them before the examiner asks.

## 9. Honest limitations (say these first, before you are asked)

1. **Scale without a marker is estimated.** Without a printed marker the camera height and lens are
   assumed (1.5 m, ~65° or EXIF), refined from the room's lines and standing objects. Results are
   *plausible*, labelled "estimated", and never used to *delete* products — only to rank and label.
   Only a marker gives **measured** metres.
2. **Single image, single floor plane.** Everything assumes a flat floor seen from one view. Stairs,
   split levels, mirrors, glass floors and extreme wide-angle lenses degrade results.
3. **Hidden floor is not seen.** Floor under a sofa is invisible; occupancy is inferred from
   contact lines and is a *lower bound*.
4. **Catalog sizes are typical, not measured.** The 3D meshes carry proportions only (exported into
   a 100 cm box). Real size = the furniture *type's* typical size fitted to the mesh proportions.
5. **Monocular depth is relative.** MiDaS gives ordering (what is in front), not metres — so it is
   used *only* for occlusion.
6. **LLM steps are supplementary.** The HF → Groq → Gemini scene pipeline returns data to the client
   but does **not** drive placement; placement is purely geometric. Those APIs are free-tier and can be
   rate-limited, so they are non-fatal by design.
7. **Metrology error budget is a placeholder.** `CALIBRATED_ERROR_PCT = 8 %` is a stated estimate,
   not yet validated by tape-measure ground truth (called out in the code).
8. **Classifier mismatch.** The ResNet18 classifier was trained on the *earlier* 480-photo, 24-class
   catalog; the live catalog is now 151 3D models in 25 types. It still serves `/api/classify-furniture`
   but is not part of the recommendation path.
9. **No user accounts.** Checkout/reviews/feedback are guest-only by product decision; admin is a single
   shared password.
10. **Payments are manual.** NayaPay is verified by the admin matching a transaction ID; there is no
    payment-gateway integration.

## 10. Future work

* Validate scale accuracy with measured ground truth and replace the placeholder error budget
* Wall detection and wall-mounted/against-wall placement rules; automatic yaw to align furniture to walls
* Learned monocular metric depth to remove the standing-height assumption
* Retrain the classifier on the 3D-render catalog and use it for auto-tagging in the admin form
* Real payment gateway, user accounts, order history, wish-lists
* Re-lighting the 3D model from the room's measured light direction
* Mobile capture flow that guides the user to place the marker and hold the phone correctly

> Verify before the viva: the home page hero shows a hard-coded **"61 Products"** stat, but the
> catalog now holds **151**. Update `frontend/index.html` (or make it dynamic) so the numbers match.
