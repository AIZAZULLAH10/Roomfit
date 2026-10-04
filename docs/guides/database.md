# Database & Catalog Pipeline

PostgreSQL via SQLAlchemy 2 (`app/db/`). Default URL (config): `postgresql+psycopg2://smartroommatch_app:…@127.0.0.1:5432/smartroommatch`
— the real password comes from `.env`, never from the code you present.

## 1. Tables

### `products`
| Column | Type | Notes |
|--------|------|-------|
| `id` | int PK | auto |
| `name` | varchar(200) | cleaned display name (export noise like "3D Model" stripped) |
| `category` | varchar(100), index | room: Living Room, Bedroom, Dining Room, Office, Kitchen, Bathroom, Outdoor |
| `subcategory` | varchar(100), index | slug, e.g. `sofas`, `coffee_tables` |
| `price` | float | PKR, derived from type + footprint |
| `tags` | text[] | `[subcategory, type, "3d"]` |
| `image_url` | text | thumbnail path (`./assets/thumbnails/<type>/<slug>.png`) |
| `width_cm, depth_cm, height_cm` | float | real size from the rescaled mesh (floor width, floor depth, height) |
| `model_url` | text | `./assets/models/<type>/<slug>.glb` |
| `color`, `color_hex` | varchar(30), varchar(7) | bucket + swatch read from the render |
| `stock` | int NOT NULL default 0 | decremented by orders, restored by cancellations; 0 ⇒ cannot be bought **or recommended** |
| `is_hidden` | bool NOT NULL default false | hides from every shopper route but keeps history |
| `created_at` | timestamptz | |

### `orders`
`id, customer_name, customer_email, customer_phone (digits), shipping_address, payment_method ('cod'|'nayapay'), payment_status ('cod'|'awaiting'|'paid'|'rejected'|'unpaid'),
payment_reference, items (**JSONB** snapshot: product_id, name, price, quantity), total_amount, status ('pending'→…), created_at`.
The items are *copied* (name/price) into the order so deleting or repricing a product never corrupts history.

### `reviews`
`id, product_id (idx), author, rating (smallint 1–5), comment, client (idx, never returned), is_hidden, created_at`.

### `feedback`
`id, upload_id (idx), product_id (idx), vote (±1), room_embedding (bytea float32 CLIP vector, nullable), created_at`. One row per (upload, product).

### `events`
`id, kind ('view'|'click'|'search'|'visit', idx), product_id (idx), query, referrer (host only, idx), path, created_at (idx)`. A flat log (not counters) so it can be grouped by day/product/referrer later; **no foreign key**, so history survives product removal.

> **No users table — by design.** Guest checkout; admin is a shared secret. Feedback, reviews and events are anonymous.
> **No foreign keys** on reviews/feedback/events/orders-items: history must outlive catalog changes.

## 2. Schema evolution
`create_all` does not alter existing tables, so `seed.py` provides `ensure_dimension_columns()` and `ensure_order_columns()` that add missing columns and backfill (e.g. `stock` backfilled to 0 before `NOT NULL`). They run at every start-up and are idempotent.

## 3. The 3D catalog pipeline (end to end)

```
raw .glb models in  frontend/assets/images/<Type>/ …            (the "drop folders": Sofas, beds, tables, v2/Outdoor, v2/cabints, v2/office, v2/tables)
        │  python -m scripts.build_catalog
        ▼
 classify type (furniture_types.type_for)   ← folder + filename keywords (most specific first, e.g. "coffee table" before "table")
 clean name + slug (strip "3D Model", accents, spaces)
 measure mesh bounding box (glb_geometry, no 3D library needed)
 optional quarter-turn if the long side is on the wrong axis (auto_orient types)
 uniform rescale to the type's REAL size (log-space best fit across 3 axes → proportions preserved)
 price = base_price × sqrt(footprint / standard footprint), rounded to Rs. 500
        │  writes frontend/assets/models/<subcategory>/<slug>.glb  +  backend/storage/catalog_manifest.json
        ▼
 python -m scripts.render_thumbnails_browser     (Playwright screenshots of the real <model-viewer> → assets/thumbnails/)
        ▼
 python -m app.db.seed                           (adds NEW products only; matched by model_url; keeps id/price/stock/reviews/orders)
 python -m app.db.seed --reset                   (TRUNCATE … RESTART IDENTITY CASCADE; loses stock; deletes clip_cache.npz)
        ▼
 python -m scripts.set_stock --all 10            (opening stock is a business fact, set deliberately)
```

### Why each step exists (viva-ready)
* **Models are rescaled offline.** The source meshes were exported normalised to a 100 cm box (proportions kept, absolute size lost). The only runtime lever in `<model-viewer>` is camera distance — which also changes perspective — so the real size is baked into the mesh.
* **Uniform scale, log-space fit.** Being twice too big and half too big are equally wrong; the geometric mean of per-axis ratios minimises that error while never distorting proportions.
* **Sizes are "typical for the type".** `FurnitureType.size_cm` (e.g. sofa 220×95×80, bed 160×200×110, coffee table 120×65×42) fitted to each mesh's proportions. *Be honest*: individual product sizes are therefore plausible, not manufacturer-measured.
* **Price by footprint** (square-root law): a piece with twice the area costs ≈ 40 % more, not double.
* **Seed adds, never overwrites.** Safe on a live store; `--reset` is opt-in because it destroys stock and ids.
* **Thumbnails from the real viewer.** An earlier software rasteriser could never match the site's PBR lighting; screenshotting `<model-viewer>` guarantees the thumbnail equals what the shopper sees. Since CLIP embeds these thumbnails and colours are read from them, recommendation and display agree.
* **Colour naming** (`data/colors.py`): dominant **k-means cluster** (not the mean) of opaque, non-shadow, non-specular pixels → one of 14 buckets (White, Cream, Beige, Tan, Brown, Grey, Black, Red, Orange, Yellow, Green, Blue, Purple, Pink). Names lose (only 27/61 early product names mentioned a colour; a third of those said "wood", a material).

## 4. Current catalog (from `catalog_manifest.json`)

153 models. By room: Living Room 61 · Bedroom 36 · Outdoor 21 · Office 15 · Dining Room 11 · Kitchen 7 · Bathroom 2.
Largest types: beds 34, coffee tables 16, end tables 14, sofas 11, office chairs 10, TV stands 8, bookshelves 7, outdoor armchairs 7.
Prices are PKR (e.g. a bed ≈ Rs. 159,500; base prices range from Rs. 26,000 side table to Rs. 350,000 kitchen set).

## 5. Useful SQL for the demo

```sql
SELECT category, count(*) FROM products WHERE NOT is_hidden GROUP BY 1 ORDER BY 2 DESC;
SELECT id, status, payment_method, payment_status, total_amount FROM orders ORDER BY created_at DESC LIMIT 5;
SELECT product_id, sum(vote) FROM feedback GROUP BY 1 ORDER BY 2 DESC;
SELECT kind, count(*) FROM events GROUP BY 1;
```
