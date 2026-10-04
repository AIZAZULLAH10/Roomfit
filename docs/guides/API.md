# API Reference

Base URL (dev): `http://127.0.0.1:8000` · Interactive docs: `/docs` (Swagger) and `/redoc` · JSON everywhere except uploads (`multipart/form-data`).

**Errors** come in three shapes (the frontend handles all of them):
1. Project envelope: `{"error": {"code": "file_too_large", "message": "…", "details": {…}}}` — upload/validation failures (`AppError`).
2. FastAPI `HTTPException`: `{"detail": "Order #5 not found."}`.
3. Request-validation (422): `{"detail": [{"loc": ["body","customer_phone"], "msg": "…"}]}`.

Admin routes need `Authorization: Bearer <token>` (from `/api/admin/login`).

---

## 1. Health
| Method & path | Response |
|---------------|----------|
| `GET /` | `{status, service, version}` |
| `GET /health` | `{"status": "healthy"}` |

## 2. Store — `app/api/products.py`
| Endpoint | Purpose |
|----------|---------|
| `GET /api/products?category=&q=&color=` | Visible products. `q` is split into words, ANDed, matched against name, category, subcategory (also with `_`→space). |
| `GET /api/products/categories` | Distinct room categories (visible products). |
| `GET /api/products/subcategories?category=` | `[{value, label, count}]` — furniture types present (label e.g. "Coffee Tables", "TV Stands"). |
| `GET /api/products/colors?category=&subcategory=` | `[{value, label, hex, count}]` — only colours that exist, most-stocked first; swatch hex is the median of that bucket. |
| `GET /api/products/{id}` | One visible product (404 if hidden/missing). |

`ProductOut`: `id, name, category, subcategory, price, tags[], image_url, model_url, width_cm, depth_cm, height_cm, color, color_hex, stock`.

## 3. Scan — `POST /api/upload`
`multipart/form-data`

| Field | Required | Meaning |
|-------|----------|---------|
| `file` | yes | JPEG/PNG/WEBP ≤ 10 MB |
| `category` | no* | Room the recommendations are for |
| `subcategory` | no* | Furniture type (hard filter) |
| `max_price` | no* | Budget in PKR (hard filter) |
| `color` | no | Colour bucket (hard filter; also disables the colour/lighting gate) |

\*The scanner UI requires room, type and budget before enabling the button.

**Response (`UploadResponse`)**
```jsonc
{
  "upload_id": "9f2c…",                      // used to attach feedback votes to this scan
  "filename": "room.jpg",
  "original_image_url": "/uploads/9f2c…_original.jpg",
  "processed_image_url": "/processed/9f2c…_processed.jpg",   // CV-annotated image
  "markers": {"found": true, "count": 1, "ids": [23]},
  "file_size_bytes": 842113,
  "message": "1 ArUco marker(s) found — IDs: [23]",
  "scene_analysis": {
    "step1": {...}, "step2": {...}, "step3": {...},          // supplementary LLM output ({} if disabled/failed)
    "items": [{"type":"placeable","box":[x,y,w,h],"label":"…","color_hex":"#00C853"}],
    "timings": {"step1_hf_seconds":…, "step2_groq_seconds":…, "step3_gemini_seconds":…, "total_seconds":…},

    "recommendations": [ /* RecommendationOut, up to 6 */ ],
    "recommendation_filter": {"removed_lighting":0,"removed_colour":0,"removed_size":3,"out_of_stock":0,"size_fallback":0,"oversized_estimated":0},

    "camera_pose": {                                      // drives the 3D viewer; null ⇒ UI shows catalog images
      "source": "marker" | "assumed",
      "position": [x,y,z], "target": [x,y,z],
      "target_pixel_pct": [0.52, 0.78],                   // where on the photo the furniture stands
      "orbit_theta_deg": …, "orbit_phi_deg": …, "orbit_radius_m": …,
      "fov_deg": …, "camera_height_m": …, "reprojection_error_px": …
    },
    "free_space": {                                       // measured on the solved floor plane; null if not available
      "point_xz": [x,z], "point_px": [px,py], "clearance_m": …,
      "width_m": …, "depth_m": …, "area_m2": …,
      "total_area_m2": …, "floor_area_m2": …, "occupied_area_m2": …, "free_pct": …,
      "max_width_m": …, "max_depth_m": …, "scale_source": "marker" | "assumed"
    },
    "room_space": {                                       // metrology tier result
      "calibration_mode": "calibrated_marker" | "estimated_contextual" | "uncalibrated_relative",
      "is_metric_reliable": true, "user_guidance_message": "…",
      "relative": {"aspect_ratio":…, "coverage_pct":…, "shape_class":"Rectangular", …},
      "dimensions": {"length_cm":…, "width_cm":…, "area_cm2":…, "margin_of_error_pct":…},
      "scale_reference": {"source_label":"Door","cm_per_px":…,"confidence":…,…}, "warnings": []
    },
    "room_style": {"palette": [[r,g,b],…], "luminance": 0.55, "warmth": 0.12, "surfaces_detected": true},
    "placement": {                                       // floor geometry for Rotate/Move; null when free_space is
      "homography": [[…],[…],[…]], "view_to_floor": [[…],[…]], "camera_xyz": [x,h,z],
      "image_size": [w,h], "margin_m": 0.1,
      "grid": {"origin_x": -4.0, "origin_z": 0.5, "cell_m": 0.05, "cols": 161, "rows": 151, "free_bits": "base64…"}
    },
    "floor_debug_url": "/processed/9f2c…_floor.jpg",      // 1 m grid on the solved floor
    "occlusion_url": "/processed/9f2c…_occlusion.png"     // RGBA cut-out drawn above the 3D layer; null if no depth
  }
}
```
`RecommendationOut`: `id, name, category, subcategory, price, image_url, similarity, match_score, match_reasons{style,colour,lighting,space,feedback}, model_url, width_cm, depth_cm, height_cm,
fits, fit_confidence, fit_warning, oversized, fit_status ("fits"|"tight"|"too_large"), free_space_cm [w,d], color, color_hex, stock`.

Typical status codes: `200`, `422` (unsupported type/too large/not an image — envelope), `500` (storage/processing). A scan takes roughly 10–30 s on CPU (the UI says "about 30 seconds").

### `POST /api/occlusion` — recut occlusion after the shopper moves a piece
JSON `{"upload_id": "<32 hex>", "x": 640.0, "y": 600.0}` (where the piece now stands, in analysed-image pixels) → `{"occlusion_url": "/processed/…_occlusion.png?v=…" | null}`.
`null` means nothing stands in front of that spot, or the scan is no longer cached (the last 8 scans are kept in memory).

## 4. Furniture classifier — `POST /api/classify-furniture`
`multipart/form-data` `file` → `[{"subcategory":"sofas","confidence":0.62}, …]` (top 3). `503` if the trained weights are not installed, `400` unreadable image.

## 5. Orders — `app/api/orders.py` (guest checkout)
| Endpoint | Purpose |
|----------|---------|
| `GET /api/orders/payment-info` | `{nayapay: {number, account_name}}` or `{nayapay: null}` when not configured |
| `POST /api/orders` | Place an order |
| `GET /api/orders/by-phone/{phone}` | Orders for a phone number (≥ 10 digits), newest first |

`POST /api/orders` body:
```json
{ "customer_name": "Ali Khan", "customer_email": "ali@example.com", "customer_phone": "0300 1234567",
  "shipping_address": "House 5, Street 2, Abbottabad", "payment_method": "cod" | "nayapay",
  "payment_reference": "required for nayapay (6–40 letters/digits/-/_)",
  "items": [{"product_id": 12, "quantity": 1}] }
```
Prices and names are **read from the database**, never trusted from the client. Errors: `400` empty cart / NayaPay unavailable, `404` unknown product, `409` out of stock / hidden / transaction ID already used, `422` field validation.
Response `OrderOut`: `id, customer_*, shipping_address, payment_method, payment_status, payment_reference, items[], total_amount, status, email_sent`.

## 6. Reviews & feedback & events (public)
| Endpoint | Purpose |
|----------|---------|
| `GET /api/products/{id}/reviews` | `{summary:{count, average, distribution{"1".."5"}}, reviews[]}` (hidden excluded) |
| `POST /api/products/{id}/reviews` | `{author, rating 1–5, comment ≤1000}` → `201`; `409` duplicate, `429` > 3/hour/client |
| `GET /api/reviews/featured` | Up to 10 recent visible reviews ≥ 4★ with comments (home-page testimonials) |
| `POST /api/feedback` | `{upload_id, product_id, vote: -1|0|1}` → `{vote, room_matched}` |
| `POST /api/events` | `{kind: view|click|search|visit, product_id?, query?, referrer?, path?}` → `204` always |

## 7. Admin — `/api/admin/*` (Bearer token)
| Endpoint | Purpose |
|----------|---------|
| `POST /login` | `{password}` → `{token, expires_at}`; `401` wrong, `503` admin not configured |
| `GET /stats` | `{total_orders, pending, revenue (excl. cancelled), by_status}` |
| `GET /orders?status=&limit=` · `GET /orders/{id}` | Orders with `next_statuses` and `next_payments` computed by the server |
| `PATCH /orders/{id}` | `{status}` — enforced state machine; cancel restores stock; NayaPay needs payment `paid` before `confirmed`; sends status email |
| `PATCH /orders/{id}/payment` | `{payment_status: paid|rejected}` — NayaPay orders still `pending`; sends payment email |
| `GET /products` · `POST /products` · `PATCH /products/{id}` · `DELETE /products/{id}` | Catalogue management. POST is `multipart` (image upload ≤ 6 MB or `image_url`); PATCH supports `stock_delta` (relative) and `is_hidden`; hiding is preferred over deleting |
| `GET /analytics?days=&limit=` | Trending (units sold), most clicked, most searched, sources, daily visits, totals |
| `GET /reviews?hidden=` · `PATCH /reviews/{id}` `{is_hidden}` · `DELETE /reviews/{id}` | Moderation |

Order status flow: `pending → confirmed | cancelled`; `confirmed → shipped | cancelled`; `shipped → delivered`; `delivered` and `cancelled` are final.

## 8. Static files
`GET /uploads/{file}` originals · `GET /processed/{file}` generated images (processed, floor grid, occlusion PNG) · `GET /product-images/{file}` dashboard-uploaded product images.
