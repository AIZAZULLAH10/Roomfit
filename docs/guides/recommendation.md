# Recommendation Engine

Source: `backend/app/services/recommendation_service.py`, `room_style.py`, `clip_service.py`,
`api/feedback.py`, orchestration in `image_processor.py`.

## 1. The question it answers

> "Of the 151 pieces in the catalog, which ones **suit this room's look, colours and light**, **physically fit** the free floor,
> are **in stock**, match **what the shopper asked for**, and are not things people already rated badly in similar rooms?"

There is **no labelled training data** for "room → best furniture", so the engine combines a *pretrained* model (CLIP) with *explicit,
explainable rules*. Every recommendation returns `match_score` and `match_reasons` so it can be explained.

## 2. Pipeline

```
shopper filters ──► HARD FILTERS (type, max price, colour, hidden, stock)
room photo ──► CLIP embedding ──► cosine similarity to every product ──► style score
room palette/light (room_style) ──► colour score, lighting score, compatibility GATE
free floor area / aspect (free_space or metrology) ──► space score
past votes in similar rooms ──► feedback adjustment
        ▼
 blended score ──► rank ──► fit labels ──► measured-scale removal ──► diversity ──► top 6
```

## 3. Signals

### 3.1 Style — CLIP (weight 0.35)
Room photo and each product thumbnail → 512-d unit vectors; `sims = embeddings @ room_vec` (cosine). CLIP similarities live in a narrow band (≈0.15–0.35),
so they are **min-max normalised to 0–1** first; otherwise the other terms would swamp them. Product embeddings are computed once and cached in
`storage/clip_cache.npz` (rebuilt automatically if the cache version, colour data or product ids no longer match).

### 3.2 Colour harmony — CIE Lab (weight 0.30)
* Room palette: **k-means (k = 4)** over pixels of the **floor and walls only** (what furniture sits against — not clutter or people), converted to **CIE Lab**
  where Euclidean distance approximates perceived difference (RGB would call navy and brown similar).
* Product colour: dominant k-means cluster of the thumbnail after dropping near-white/near-black (studio background).
* `score = clip(1 − nearest_palette_distance / 90, 0, 1)` — the **nearest** entry, not the average: a piece only has to agree with *one* surface to look at home.

### 3.3 Lighting (weight 0.20)
Ideal furniture tone is the **opposite** of the room's: dim rooms (mean luminance ≤ 0.40) want lighter pieces (ideal 0.62), bright rooms (≥ 0.68) tolerate darker (0.42), else 0.52.
`score = clip(1 − |product_luma − ideal| / 0.6, 0, 1)`. Furniture exactly matching ambient level tends to disappear.

### 3.4 Space (weight 0.15) — scored, not only filtered
* With a measured free area: `coverage = footprint / free_area`; best at **≈ 33 % coverage** → `score = clip(1 − |coverage − 0.33| / 0.8, 0, 1)`
  (far less looks lost; far more can't be walked around).
* Without scale: compare **aspect ratio** in log space (a long thin gap suits a sofa/console; a squarer one a table): `score = clip(1 − |ln(product_aspect) − ln(zone_aspect)| / 1.6, 0, 1)`.

### 3.5 Blend
`score = (0.35·style + 0.30·colour + 0.20·light + 0.15·space) / Σ(weights present)`. Terms that cannot be computed are simply left out and the rest are re-normalised.
Weights are **deliberate, not tuned** (style leads because CLIP is the only component validated on real furniture imagery) — say so honestly; there is no tuned optimum or user study yet.

### 3.6 Learned feedback (±0.20)
Good/bad buttons post `{upload_id, product_id, vote ∈ {−1, 0, +1}}`. The vote is stored with the **room's CLIP embedding**. For a new room:

```
w_i    = 0.30  +  0.70 · clip((cos(room_i, room_now) − 0.60) / 0.40, 0, 1)     # every vote counts a little; similar rooms count more
adj    = Σ vote_i · w_i / (Σ w_i + 3)                                         # the "+3" prior shrinks toward 0 so one vote cannot dominate
score += 0.20 · adj
```
This is **preference learning on top of a frozen CLIP**: no weights change, the *evidence* does. One row per (scan, product); repeating a click edits the vote; `0` removes it.
The recommender remembers the last 300 room embeddings in memory so a vote can find the room it was about (`room_matched` in the reply).

## 4. Hard constraints (filters, not scores)

Applied in this order for every candidate (cheap first):

1. room category matches · 2. furniture type matches · 3. price ≤ budget · 4. colour matches (if chosen)
5. product not hidden · 6. **stock > 0** (counted as `out_of_stock` after the shopper's own filters)
7. **Compatibility gate** (only when no colour was explicitly requested):
   * *Lighting:* in a dim room, a piece must be at least `max(0.30, room_luma + 0.15)` bright — dark furniture in a dark room is rejected.
   * *Colour:* a coloured piece (Lab chroma > 6) whose hue/saturation (a,b) is further than 12 (18 if the palette came from the whole frame) from **every** room surface is rejected. Neutrals (white/grey/black) are never rejected. Lightness is deliberately *not* used here — that is the lighting rule's job; mixing them would make the two contradict.

Why filter instead of score? Someone who asked for a beige sofa under Rs. 150,000 does not want a beautifully matched grey armchair; and a strong style match must not carry a piece that clashes.

If the gate removes every candidate the engine returns **nothing** (and reports `removed_lighting` / `removed_colour`) rather than falling back to the clashing furniture; the UI explains why.

## 5. After ranking (in `ImageProcessor`)

1. Take the top 32 (`diverse=False`) so a later fit filter can pick *the sofa that fits* rather than the first sofa.
2. `FloorMetrology.annotate_fit` (marker/contextual/relative tiers) then **overridden by the measured rectangle**: `free_space.fit_status` → `fits / tight / too_large`, plus `free_space_cm`.
3. Split into **fitting** and **rest**:
   * **Measured scale (marker):** only fitting pieces survive (`removed_size` counted). If none fit, the closest are shown flagged `oversized` (so the page is never mysteriously empty).
   * **Assumed scale:** nothing is removed; `oversized` is set only for clear overruns, which sort last (so the first piece shown fits).
4. `_diversify_recommendations(limit=6)` — one per subcategory first, then fill.

## 6. Output fields (per recommendation)

`id, name, category, subcategory, price, image_url, similarity, match_score, match_reasons{style,colour,lighting,space,feedback}, model_url, width_cm, depth_cm, height_cm,
fits, fit_confidence, fit_warning, oversized, fit_status, free_space_cm, color, color_hex, stock` — see [API.md](API.md).

`recommendation_filter` in the response explains empties: `removed_lighting`, `removed_colour`, `removed_size`, `out_of_stock`, `size_fallback`, `oversized_estimated`.

## 7. Defending the design

* **Why CLIP?** No training data; CLIP gives strong visual-style similarity zero-shot. *Limitation acknowledged:* it ignores size and precise colour, so those are added explicitly.
* **Why not just ask an LLM?** Non-deterministic, slow, rate-limited, not explainable numerically, no physical fit.
* **Why Lab colour?** Perceptual uniformity.
* **How do you know the weights are right?** They are reasoned priors, not tuned; a user study / A/B test with feedback data is future work. The feedback loop is the mechanism to adapt them to real preferences.
* **Cold start?** With no votes, feedback contributes nothing; ranking is purely the four content signals.
