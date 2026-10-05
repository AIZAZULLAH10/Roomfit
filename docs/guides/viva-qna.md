# Viva Preparation — Questions, Answers & Demo Script

How to use this: read the answers *aloud*, then re-say them in your own words. Examiners test understanding, not memorisation.
Where an answer admits a limitation, **say it confidently** — "this is a known limitation, here is why and here is the fix" scores higher than being caught out.

---

## A. The 60-second pitch

> "Buying furniture online, you can't tell if it will fit or suit your room. SmartRoomMatch is a furniture store with a room scanner. You upload one photo of your room.
> We segment the floor with a semantic model, recover the camera's geometry — exactly from a printed ArUco marker, or approximately from the room's own lines and objects when there's no marker —
> and measure the free floor in metres. Then we rank our 151-piece 3D catalog by style using CLIP, colour, lighting and physical fit, and render each piece as a 3D model standing on your actual floor,
> at the right scale, with a clear Fits / Tight / Too-large verdict. Around that is a complete store: search, reviews, guest checkout, order tracking, and an admin dashboard."

## B. Five-minute demo script

| Step | Do | Say |
|------|----|-----|
| 1 | Open the home page | "Store plus scanner; the hero compares a room photo with what the system produced." |
| 2 | Scanner: choose *Living Room → Sofas → Under Rs. 250,000* | "These are hard filters — the shopper's own constraints are never overridden by a style score." |
| 3 | Upload a photo **with the marker** | "ArUco gives four corners of a known 20 cm square; `solvePnP` yields the exact camera pose." |
| 4 | Show the room readout | "Floor, free and occupied area in m², and the largest rectangle that fits — measured on a top-down grid, not in pixels." |
| 5 | Show the 3D model, rotate | "A `<model-viewer>` configured with the solved field of view and camera angle, so it matches the photo's perspective." |
| 6 | Click **Show floor grid** | "A 1 m grid on the solved floor — if it lies flat with square tiles, the geometry is right. This is how we verify it visually." |
| 7 | Point out a *Too large* chip | "With a marker, scale is measured so oversized pieces are removed; without one they're only labelled." |
| 8 | Re-run **without** the marker | "Estimated scale from horizon, object heights and EXIF — labelled as estimated, never presented as exact." |
| 9 | 👍/👎 a recommendation | "Stored with the room's CLIP embedding; similar rooms learn from it." |
| 10 | Add to cart → checkout → admin | "Transactional stock with row locks; server-enforced order state machine; payment verification." |

**If the live demo fails:** keep 2–3 pre-run result screenshots (with/without marker, floor grid) and the `/docs` page open. Say what the failure *means* (e.g. "no internet → CDN viewer script blocked").

---

## C. Project & motivation

**Q1. What problem does it solve and for whom?**
Shoppers can't judge fit, colour and look before buying; returns of large furniture are costly. It targets online furniture shoppers (here, Pakistani market: prices in PKR, COD and NayaPay).

**Q2. What is novel versus an existing "AR furniture" app?**
It works from a *single ordinary photo* (no AR hardware/ARKit), reports **metric** free space with an honest accuracy tier, ranks by *fit + colour + light + style*, and gives a *verdict*, not just a picture. It also degrades gracefully when there's no marker.

**Q3. What is the scope and what is out of scope?**
In: scan, measure, recommend, 3D preview, store, checkout, admin. Out: accounts, payment gateway, wall detection, AR on a live camera feed, real-time video.

**Q4. How did the project evolve?**
30 % milestone: static catalog, upload, ArUco, LLM description. Then PostgreSQL, orders, CLIP, a custom classifier. Then admin panel, reviews/feedback, 3D catalog and the geometry stack. We moved from *LLM-drawn boxes* to *geometry* because LLM boxes are coarse and non-metric.

**Q5. Who did what?**
Frontend & UI — Abdullah; backend — Aizaz Ullah; AI — Zarak Khan; supervisor Ms. Hifza Ali. *(Confirm and adapt to what each person actually built.)*

---

## D. Architecture & engineering

**Q6. Describe the architecture.**
Static frontend ↔ FastAPI backend ↔ PostgreSQL; ML models run locally in the backend; optional cloud LLMs. Layers: routes → services → cv → db. See [architecture.md](architecture.md).

**Q7. Why FastAPI?**
Type-driven validation with Pydantic, automatic OpenAPI docs, dependency injection, async-capable, fast.

**Q8. Why PostgreSQL instead of MongoDB?** (the 30 % scope mentioned MongoDB)
Orders and stock need **transactions and row locks** — two buyers cannot take the last unit. Relational integrity, JSONB for order-item snapshots, ARRAY for tags. Data is naturally relational.

**Q9. What is "graceful degradation" here? Give an example.**
Every ML/AI step is non-fatal. No marker → assumed pose; no SegFormer → classical masks; no MiDaS → no occlusion; no LLM key → skip those steps; no SMTP → order still saved. The response always says which tier it used.

**Q10. How do you prevent overselling?**
`SELECT … FOR UPDATE` on each product row inside one transaction, check stock, decrement, insert the order, commit. The second concurrent buyer waits, re-reads the decremented stock, and gets a 409.

**Q11. Why send email after the commit?**
The order is the record. A mail failure must not undo a sale; the API returns `email_sent=false`.

**Q12. How is the admin secured?**
No user table (single operator, guest shop). Password compared with `hmac.compare_digest`; token = HMAC-SHA256-signed payload with expiry (8 h); `require_admin` dependency on all routes; 503 when no password is configured ("off, not open").

**Q13. What stops SQL injection / XSS?**
SQLAlchemy uses parameterised queries; frontend escapes all user text (`esc()`) before inserting into HTML; Pydantic validates inputs.

**Q14. How do you stop review spam?**
Rating 1–5, length caps, whitespace collapse, 3 reviews/hour per client, duplicate-text block, admin hide/delete. *Gap:* the limiter is in-memory (resets on restart, per process).

**Q15. How does the order flow stay consistent?**
A server-side state machine (`pending → confirmed|cancelled → shipped → delivered`); NayaPay orders cannot be confirmed until payment is marked `paid`; cancelling restores stock once. The UI only shows buttons the server computed as legal.

**Q16. Scalability?** *(be candid)*
The scan handler is `async def` but calls the heavy synchronous `ImageProcessor.process()` directly, so one scan (≈10–30 s on CPU) blocks the event loop for other requests. In production we would run it in a worker thread/process pool or a job queue (Celery/RQ) and poll for the result, add a GPU, and cache models per worker.

**Q17. Why vanilla JavaScript, not React?**
A handful of independent pages, no build step, instant load, easy to demo. Trade-off: manual rendering; mitigated with small modules and an escape helper.

---

## E. Computer vision & geometry (expect the deepest questions here)

**Q18. How do you get real-world size from one photo?**
Three tiers. (1) A marker of known size → exact pose and a floor homography → metres. (2) No marker → assume camera height, recover horizon and focal length from the image → approximate metres. (3) Nothing usable → relative proportions only. The system labels which tier it used.

**Q19. What is a homography and why does it work here?**
A 3×3 matrix mapping one plane to another under perspective. The floor is a plane, so floor points `[X, Z, 1]` map to image pixels by `H = K·[r1, −r2, t]`; invert it to go pixels → metres.

**Q20. Why ArUco rather than a QR code or a coin/A4 sheet?**
ArUco is designed for pose estimation: robust fast corner detection with error correction in OpenCV, precise sub-pixel corners, orientation-aware. `DICT_4X4_50` gives large, easy-to-detect cells.

**Q21. How does `solvePnP` find the camera?**
Given the four 3-D corners of the marker (±10 cm) and their four 2-D image points, plus intrinsics, it solves for rotation and translation. We use `SOLVEPNP_IPPE_SQUARE`, specialised for planar squares.

**Q22. What is the planar pose ambiguity and how do you resolve it?**
A square in perspective has two nearly identical solutions (mirror twins). We keep the one that places the camera **above the floor** (0.2–6 m, < 30 m away) and has the lowest reprojection error; an iterative solver backs it up near-frontal views. A pose with reprojection error > 4 px is rejected.

**Q23. What are the camera intrinsics?**
Principal point at the image centre, no distortion, focal length from the horizontal FOV: EXIF 35 mm-equivalent focal length when available, otherwise 65° across the **long side** (applying it to the width of a portrait photo made furniture ~1.6× too large — a bug we fixed).

**Q24. How do you estimate the horizon without a marker?**
From the room's straight edges: detect line segments (LSD), keep oblique ones, find the vanishing point where most converge using **RANSAC**, refine by weighted least squares. Every vanishing point of horizontal lines lies on the horizon, so its row is the horizon row. Works in an empty room.

**Q25. How do you estimate camera height?**
The horizon cuts every standing object at eye level: `height = object_height × (y_base − y_horizon)/(y_base − y_top)`. Objects with known heights (door 205 cm, person 170, fridge 175…) vote; a weighted median with the usual 1.5 m as one more witness prevents one bad detection from moving it. Lying-down people are rejected by an aspect-ratio test.

**Q26. How do you know the estimated tier is right?**
We don't claim it is exact — it's *plausible* and labelled "estimated". Unit tests recover known synthetic cameras; the floor-grid overlay lets anyone verify the plane visually. A tape-measure validation study is future work.

**Q27. Why measure free space on a top-down grid?**
In the image a square metre near the camera covers many more pixels than one far away, so "largest blob" is always the foreground. Resampling the mask into metres via the homography removes perspective; area, clearance and rectangle sizes are then directly comparable.

**Q28. Explain the distance transform step.**
On the free-space grid (5 cm cells, eroded by a 10 cm safety margin), the distance transform gives each cell the distance to the nearest obstacle. Its maximum is the most open point and its value is the clearance (≥ 0.25 m required). We then find the largest free rectangle (greedy from that point and an exact maximal-rectangle algorithm) and centre the furniture in it.

**Q29. How do you decide a sofa "fits"?**
Footprint width ≤ rectangle width and depth ≤ depth, unrotated (because the 3D layer draws it unrotated). Marker scale: otherwise too large. Estimated scale: within +25 % of the largest free rectangle → "tight", else too large.

**Q30. Why does measured scale remove products but estimated scale only labels them?**
A guess must never delete a product from a shopper's results; only a measurement may.

**Q31. What about floor hidden under furniture?**
It can't be seen. We infer it from contact lines (where furniture meets visible floor) as a *lower bound*, and say "at least" in the UI.

**Q32. How does occlusion work?**
MiDaS gives relative inverse depth. Pixels nearer than the placement point (4 % of depth range margin) and not floor are copied from the photo into a transparent PNG drawn above the 3-D viewer — so a nearer armchair correctly covers the sofa.

**Q33. Why not use depth for everything?**
Monocular depth has an unknown scale/offset per photo. We tried recovering the horizon from it (not identifiable: three unknowns, two observables) and separating floor from furniture by depth deviation (floor deviated 6.75σ, a sofa 5.11σ). So it is used only for ordering.

**Q34. What failed before SegFormer?**
Brightness thresholds (floor marked as furniture), edge density (wood grain busier than a table), depth trend, and COCO detection (no coffee tables/rugs). All infer meaning from statistics; ADE20K segmentation answers "is this floor?" directly.

**Q35. How is the 3D model made to match the photo?**
`<model-viewer>` is given the solved vertical FOV, the camera orbit angles around the floor target, locked elevation and distance; the layer is translated so the floor point lands on the chosen pixel; models are pre-scaled to real centimetres.

**Q36. What is the accuracy?**
With a marker the code states an error budget of 8 % — **a placeholder**, not yet validated by tape measure (the code says so). Without a marker errors are larger and labelled. Be honest: formal accuracy evaluation is future work.

**Q37. What if the floor isn't flat or the photo is a mirror/panorama?**
Out of model assumptions: single planar floor, pinhole camera, no lens distortion. Results degrade; future work includes distortion calibration.

---

## F. AI / ML

**Q38. Which models do you use and why each?**
YOLOv8n-seg (objects + outlines → size references), SegFormer-B0/ADE20K (floor semantics), MiDaS-small (depth ordering), CLIP ViT-B/32 (style similarity), ResNet18 (our fine-tuned classifier), three LLMs (supplementary scene JSON). See [AI.md](AI.md).

**Q39. Which model did *you* train?**
The ResNet18 furniture classifier: ImageNet-pretrained, final layer replaced with 24 outputs, fine-tuned on Colab GPU on the earlier 480-image catalog. *Have your training numbers ready (epochs, optimiser, learning rate, validation accuracy) — they are in the Colab notebook, not the repo.*

**Q40. Is the classifier used in recommendations?**
No. CLIP drives recommendations. The classifier backs `/api/classify-furniture`, intended for auto-tagging new catalog photos; it needs retraining on the current 3D-render catalog.

**Q41. What is transfer learning vs fine-tuning?**
Transfer learning reuses features learned on a large dataset. Fine-tuning continues training some/all layers on our data. CLIP is used zero-shot (no training); ResNet18 is fine-tuned.

**Q42. What is CLIP and why use it?**
A model trained on image-text pairs that places images in a shared embedding space. Visually and stylistically similar images get a high cosine similarity. There is no labelled "room → best furniture" dataset to train on, so a pretrained embedding is the right tool.

**Q43. What are the LLMs for, and are they essential?**
They produce structured JSON (entities, zones, refined items). They are supplementary: the scanner's placement doesn't depend on them. Free-tier rate limits make them unsuitable as the foundation; each step has a 20 s budget and a fallback.

**Q44. Why SegFormer-B0 and not a larger model?**
Latency on CPU (~1.6 s). Larger variants are more accurate; moving to B2+/GPU is an easy upgrade (one constant).

**Q45. How do you evaluate the ML?**
Honest answer: mostly qualitative and unit-test-based; no benchmark dataset of annotated rooms. Next steps: annotate ~100 rooms with tape-measured floors to quantify metric error; user study for recommendation quality.

---

## G. Recommendation

**Q46. How are recommendations ranked?**
`0.35·style(CLIP) + 0.30·colour(Lab) + 0.20·lighting + 0.15·space`, re-normalised over available terms, plus up to ±0.20 from learned feedback. Hard filters first (type, price, colour, stock, hidden). Details: [recommendation.md](recommendation.md).

**Q47. Why those weights?**
Reasoned, not tuned: style leads because CLIP is the only component validated on real furniture imagery; colour and lighting refine and also *gate*. Tuning via feedback/A-B test is future work.

**Q48. Why filters for some things and scores for others?**
Shopper's explicit constraints are non-negotiable → filters. Fuzzy suitability → scores.

**Q49. How does feedback learning work without retraining?**
Votes are stored with the room's CLIP embedding. For a new room each vote is weighted `0.3 + 0.7·similarity(room)` and averaged with a prior of 3 pseudo-votes, so one vote nudges but cannot dominate; bad votes sink a piece most in similar rooms. The model is frozen; the evidence changes.

**Q50. Cold start?**
No votes → ranking uses only the four content signals.

**Q51. Why would a good-looking piece be hidden?**
Compatibility gate: dark furniture in a dim room, or a coloured piece whose hue is far from every surface in the room. Neutrals are never rejected. If the shopper picks a colour, the gate is skipped.

---

## H. Data & catalog

**Q52. Where did the 3D models come from and how are sizes real?**
151 `.glb` models. They arrive normalised to a 100 cm box (proportions only). Each type has a typical real size (sofa 220×95×80 cm…); `build_catalog.py` rescales each mesh uniformly (log-space best fit), preserving proportions. *Be honest:* sizes are typical-for-type, not manufacturer-measured.

**Q53. How are prices set?**
Type base price × √(footprint ratio), rounded to Rs. 500 — an area-law that keeps relative prices plausible. They are illustrative.

**Q54. Why are thumbnails screenshots of the 3D viewer?**
A software renderer never matched `<model-viewer>`'s physically based lighting. Screenshots (Playwright) are guaranteed identical to what the shopper sees; CLIP and colour extraction use the same images.

**Q55. Why was the 2-D "paste the product into the room" idea abandoned?**
Catalog photos were full interior-design scenes, not isolated products, so background removal cut out wrong objects. 3-D meshes solved it (real alpha, real geometry, rotatable). See [ROOM_STAGING_FEASIBILITY.md](ROOM_STAGING_FEASIBILITY.md).

---

## I. Testing & quality

**Q56. How did you test it?**
97 automated tests (96 pass; one stale validator test being fixed). The geometry tests build synthetic scenes with a *known* camera/floor so the answer is known in metres and asserted: pose recovery, below-floor rejection, horizon from lines, height estimation, EXIF lens maths, free-space placement/clearance/area, fit verdicts. Plus a synthetic metrology verifier and the floor-grid overlay for visual checks.

**Q57. What's the weakest part of your testing?**
No end-to-end API tests, no frontend tests, no real-photo accuracy benchmark. They'd be the next investment.

**Q58. What bugs did you find that taught you something?**
(Choose two:) portrait photos treated as wide-angle → furniture 1.6× too large (fix: apply FOV to the long side); 12° down-tilt assumption doubled furniture size (fix: level camera by default + horizon from lines); string-vs-number ids made cart removal silently fail (fix: normalise ids); a single misread fan detection put the camera at 0.62 m (fix: standing-height prior as an extra witness).

---

## J. Ethics, privacy, limitations, future

**Q59. Privacy?**
No accounts; uploads saved under random UUID names. *Gap to disclose:* uploaded room photos remain in `storage/uploads` and there is no automatic deletion or consent screen yet — a retention policy would be added for production.

**Q60. Biggest limitations?**
Estimated scale without a marker, single-image/single-plane assumption, hidden floor, typical (not measured) catalog sizes, blocking synchronous scan, manual payments, placeholder error budget. All listed in [project.md §9](project.md).

**Q61. What would you do with another 6 months?**
Tape-measure validation + published accuracy; wall detection and snap-to-wall placement; learned metric depth; retrain classifier on the 3D catalog; background job queue + GPU; real payment gateway & accounts; mobile capture guidance.

**Q62. Why should we trust it if the scale is estimated?**
Because it says it's estimated, ranks rather than deletes in that mode, and offers the marker as the path to exactness — honest uncertainty is a design requirement, not an afterthought.

---

## J2. The Rotate / Move feature

**Q63. Can the shopper move the furniture? How do you stop it overlapping things?**
Yes — two toggles (off by default). Every move or turn is checked against the free-floor grid the server measured: the piece's whole turned footprint plus a 10 cm margin must lie on free floor; floor the photo doesn't show counts as blocked, so it can't leave the picture. A blocked drag slides along the obstacle.

**Q64. Why not just move the picture of the sofa with CSS?**
Moving away from the camera must make it smaller and change the viewing angle. We move it in **floor metres** and re-aim the camera (`orbit = camera − target`), so perspective stays correct. A CSS shift would look like a floating sticker.

**Q65. Isn't a server round-trip per mouse move too slow?**
There is none: the server sends its homography and the 5 cm free-space grid once; the browser does the same maths locally. Unit tests prove the browser's re-aim reproduces the server's camera orbit exactly. Only the occlusion cut-out is recomputed on the server, once, when the drag ends.

**Q66. What did testing in a real browser reveal?**
Two pre-existing bugs invisible in unit tests: `<model-viewer>` silently rejected long decimal angles and viewed the furniture from beneath the floor, it clamped the field of view to 30°, drawing furniture ~1.5× too large, and for portrait photos it read our vertical angle as the horizontal one, drawing furniture 25 % too small. Also, marker scans ignored the floor between the camera and the marker. All fixed and covered by tests and a browser check.

**Q67. Without a marker, isn't a resized preview dishonest?**
Only the picture changes. Without a marker the scale is a guess, so a bad guess would draw a sofa filling the whole photo or as a speck. We keep the preview between 15 % and 45 % of the photo width and say so on screen ("Preview size adjusted for viewing"). The card still shows the real W×D, and the fit label and the move checks use the real size. With the marker, the size is measured and never adjusted.

## K. Curveball questions

* **"Can you change the marker size?"** Yes: set `MARKER_SIZE_CM`; every metric depends on it.
* **"What if two markers appear?"** The first detected marker's corners are used for pose/metrology.
* **"Why is the first scan slow?"** Lazy model loading and the CLIP catalog cache build; later scans reuse them.
* **"What happens if the marker is partly hidden?"** ArUco won't detect it → fallback tier.
* **"What stops the model standing inside a wall/sofa?"** It's placed only in free floor cells ≥ 10 cm from obstacles, inside the largest free rectangle, and snapped to a genuinely free pixel.
* **"Show me where the camera height comes from in the code."** `camera_pose.py: estimate_camera_height` / `_estimate` (marker) — `image_processor.py` §10c-bis.
* **"Which file is the heart of the system?"** `services/image_processor.py` (orchestration) and `cv/camera_pose.py` + `cv/free_space.py` (geometry).
* **"Is any of this hard-coded?"** Marker size, FOV defaults, reference priors, score weights and thresholds are named constants with comments; type sizes live in `data/furniture_types.py`.

## L. Cheat-sheet of numbers
`20 cm` marker · `DICT_4X4_50` · `≤4 px` reprojection · `0.2–6 m` plausible camera height · `1.5 m` assumed height · `65°` default FOV (long side) · `5 cm` grid cells · `10 cm` safety margin · `0.25 m` min clearance ·
`+25 %` assumed-scale tolerance · weights `0.35/0.30/0.20/0.15` · feedback `±0.20` · prior `3` · `33 %` ideal coverage · CLIP `512-d` · classifier `24` classes · catalog `151` models / `25` types / `6` rooms · `20 s` LLM step budget · `10 MB` upload cap · `8 h` admin token · last `8` scans cached for occlusion recuts · one stage width of drag = `360°`.
