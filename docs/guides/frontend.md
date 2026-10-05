# Frontend Guide

Location: `frontend/`. **Vanilla HTML + CSS + JavaScript (ES modules)** — no React/Vue/Angular, no bundler. Served by any static server; in development
`python dev_server.py` (port **5500**, sends `Cache-Control: no-store`) so stale JS is never shown.

**Why no framework?** The site is a handful of mostly-independent pages; native ES modules give clean separation (`api/`, `components/`, `pages/`, `utils/`)
with zero build step, instant load and nothing to configure for a demo. State is small (cart, theme, one scan result). The trade-off is manual DOM rendering
(template strings) and manual escaping — handled consistently with an `esc()` helper on every user-supplied string.

## 1. Pages (`frontend/pages/` + `index.html`)

| Page | Script | What it does |
|------|--------|--------------|
| `index.html` | `storePage.js`, `testimonialsFeed.js`, `revealShot.js` | Hero with drag-to-compare before/after, "how it works", categories, featured products, real testimonials |
| `pages/products.html` | inline module + `productsApi.js` | Sidebar filters (search, category, price, colour), sort, product grid; reads `?category=` from links |
| `pages/product-detail.html` | `productDetailPage.js` | Gallery, info, quantity, add-to-cart / buy-now, accordion, **View in 3D** dialog, reviews, related products |
| `pages/scanner.html` | `scannerPage.js` | **The room scanner** (see §3) |
| `pages/checkout.html` | `checkoutPage.js` | 4-step checkout: cart → delivery → payment → confirm |
| `pages/track-order.html` | inline | Look up orders by phone number |
| `pages/admin.html` | `adminPage.js`, `adminCatalogue.js` | Sign-in, orders/payments, catalogue, analytics, reviews |
| `pages/about.html` | — | Team and project story |

## 2. Folder structure

```
frontend/
├── index.html · config.js (API_BASE + ROUTES) · dev_server.py
├── pages/                         HTML pages
├── tools/thumbnail-harness.html   renders one GLB for screenshotting (used by the backend thumbnail script)
└── assets/
    ├── css/        main.css (tokens, navbar, buttons, footer) + one stylesheet per page
    ├── js/
    │   ├── api/         apiClient.js (single fetch wrapper) · productsApi · uploadApi · ordersApi · adminApi
    │   ├── components/  navbar · footer · cart · toast · productCard · productCarousel · reviews · feedbackBar ·
    │   │                model3dStage (scanner) · model3dViewer (View-in-3D dialog) · revealShot · announcement · backToTop · logo · testimonial*
    │   ├── pages/       one module per page
    │   └── utils/       theme · track (analytics) · scrollReveal · pageTransition · placeholder
    ├── models/      151 .glb files, grouped by furniture type
    ├── thumbnails/  151 PNG renders (transparent background)
    ├── images/      icons, drop folders, team photo
    └── hero/        before/after images for the home hero
```

## 3. The scanner page (`scannerPage.js`, ~900 lines)

**Inputs (all required except colour):** room (loaded from `/api/products/categories`), furniture type (loaded *per room* from `/subcategories`, with counts), budget, photo (drag & drop, MIME + 10 MB checked client-side).
Colour swatches are built from colours that *actually exist* for that room/type, and are hidden if there is only one — so no choice is a dead end.
The **Analyze** button stays disabled and a status line says exactly what is still missing.

**On submit:** `uploadImage()` → `POST /api/upload` (multipart). While waiting: spinner and "this can take about 30 seconds".

**Rendering the result**
1. **Room readout** — tiles: floor visible, free m², occupied m², largest piece that fits (W×D cm), room light (dim/balanced/bright + warm/cool/neutral), palette swatches, and a sentence saying whether scale was *measured from the marker* or *estimated*.
2. **3D staging** — the room photo is the backdrop; `model3dStage.js` overlays a `<model-viewer>` using `camera_pose`:
   * `field-of-view = fov_deg` across the narrower side — the horizontal angle for portrait photos (with `min/max-field-of-view` set too, or `<model-viewer>` clamps it to 30°); orbit locked to the solved `phi` and `radius`; numbers rounded to 3 decimals (long decimals are silently rejected — the bug that drew furniture from beneath the floor);
   * the piece starts **facing the camera**;
   * with an estimated scale the piece is scaled to between 15 % and 45 % of the photo width (`displayScaleFor`), with a "Preview size adjusted for viewing" note; marker scans are never resized;
   * the layer is translated by `target_pixel_pct` so the model's floor point lands on the chosen floor spot;
   * `fitStageToImage` keeps stage and photo pixel-aligned (and re-aligns on resize).
3. **Occlusion layer** — `<img id="staged-occlusion">` (the RGBA cut-out of nearer objects) sits above the 3D layer.
4. **Fit chip & note** — "Too large for this space" / "Tight fit — measure first", with needed size vs largest free floor; a piece that fits gets no warning.
5. **Rotate 360° / Move toggles** (`placementControls.js` + `utils/floorFrame.js`) — both off by default, one at a time. Rotate: drag sideways to turn the piece a full turn. Move: drag it across the floor. Every change is checked against the free-floor grid the backend measured — the whole turned footprint plus a 10 cm margin must be on free floor — so the piece can neither overlap furniture nor leave the photo; a blocked drag slides along the obstacle. Position is kept in metres and the camera re-aimed, so the piece shrinks as it moves away. After a move the occlusion layer is recut (`POST /api/occlusion`).
6. **Floor grid toggle** — swaps the backdrop to the 1 m grid image (hides the model while checking the plane).
7. **Recommendation cards** — product cards with fit badge and a 👍/👎 bar (`feedbackBar.js`). Votes are keyed by `upload_id`; the same piece can appear twice (3D hero + card) so bars are kept in sync.
8. **Honest empty states** — the UI explains *why* nothing was shown: out of stock, nothing fits the floor, clashes with colours/light, or budget/colour too narrow (`_emptyReason`, driven by `recommendation_filter`).
9. If no usable pose exists, it shows catalog images with the caption "no floor area could be measured".

## 4. Shared behaviour

* **`apiClient.apiFetch`** — the *only* place `fetch` is called; parses all three backend error shapes into an `ApiError` with a readable message (field-level for validation).
* **Cart** (`cart.js`) — `localStorage` key `srm_cart`, id comparison normalised to strings (an old bug: DOM attributes are strings, API ids are numbers, so "remove" silently did nothing); emits `cart:changed`.
* **Theme** (`theme.js`) — dark default, light via `[data-theme="light"]`; stored in `srm_theme`; an inline `<head>` script applies it before first paint (no flash).
* **Checkout** — four validated steps; the final button re-checks everything (`canPlaceOrder`) and the backend validates again — *a gate that only exists in the UI is not a gate*. NayaPay shows the account and requires the transaction ID.
* **Analytics** (`track.js`) — `navigator.sendBeacon` (survives page unload) for views/clicks/searches/visits; every failure swallowed.
* **Reviews** — escape-everything rendering, star summary from the server, rate-limit errors surfaced as toasts.
* **Admin** — buttons are generated from each order's server-computed `next_statuses` / `next_payments`, so the UI cannot offer an illegal transition; a 401 fires `admin:signed-out` and returns to the sign-in screen.
* **3D "View in 3D"** — `<model-viewer>` script and the (up to ~50 MB) mesh are fetched only when a shopper opens the dialog, so a grid of cards costs nothing.

## 5. Design system

CSS custom-property **design tokens** in `main.css` (colours, spacing, radii, shadows `--shadow-sm … --shadow-xl`); semantic tokens re-declared for light theme.
Typography (tokens `--font-heading` / `--font-body`): **Playfair Display** serif for headings, **Poppins** for body text. Glassmorphic navbar (`backdrop-filter`), hover-lift/transition micro-animations, staggered card reveals via `IntersectionObserver` (`scrollReveal.js`), responsive sidebar filters on mobile.

## 6. Things to know before the viva

* `config.js` hard-codes `API_BASE = http://127.0.0.1:8000` — one line to change for deployment.
* `<model-viewer>` is loaded from the jsDelivr CDN (v3.5.0); a fully offline demo needs it vendored locally.
* The home hero statistic "61 Products" is hard-coded and now out of date (catalog = 151) — update before presenting.
* `EasyPaisa` still appears in the frontend/email label maps, but the backend only accepts `cod` and `nayapay`.
