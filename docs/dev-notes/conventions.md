# Conventions (as the existing code does them)

## Python (backend)
- Module docstring says **what problem the module solves and why this approach** — including what was
  tried and failed (see `cv/scene_parse.py`, `cv/depth.py`). Keep that habit; it is viva material.
- Tunables are module-level `Final` constants with a `#:` comment giving the reason for the value.
- `app/cv/*` and ML services **never raise to the caller**: public functions wrap a private `_impl`
  in `try/except`, log `"(non-fatal)"`, and return `None`/a neutral default.
- Pydantic response models in the route file; optional analysis blocks go through `_optional()` in
  `api/upload.py` so one malformed block cannot fail a scan.
- Heavy models lazy-load behind a lock (`DepthEstimator`, `SceneParser`, `ClipService`).
- Tests build **synthetic scenes with known answers** (known camera, known floor) and assert metres.
- Routes doing CPU work should be plain `def` (FastAPI runs them in a thread pool). `upload_image`
  is `async def` calling sync work — a known issue, don't copy it.

## JavaScript (frontend)
- Vanilla ES modules, no build step. Each file opens with a doc comment explaining its job.
- All HTTP through `api/apiClient.js` (`apiFetch`); URLs from `config.js` `ROUTES`.
- Escape every user/server string inserted as HTML (`_esc`/`esc`).
- Pure maths lives in `utils/` with no DOM (testable from Node). Components return controller objects
  with `destroy()`; listeners hang off one `AbortController` where practical.
- Cache-busting: bump `?v=N` on an import (and on the page's script/CSS tags) when the module changes.

## Git
- Feature branch per change; small commits that each work on their own; messages explain *why*.
- Never commit `backend/.env`; thesis files in `docs/reports/` are intentionally untracked.
