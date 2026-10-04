# Can we composite recommended furniture directly into the uploaded room photo?

> **Status: resolved — the approach changed.** This note records why the *2-D cut-out* approach failed. The blocker it
> identifies (catalog photos were whole interior scenes, not isolated products) was removed by **rebuilding the catalog as
> 3D models** (`.glb`). Furniture is now rendered as a 3D mesh over the room photo using the solved camera pose
> (see [computer-vision.md](computer-vision.md) §5 and [database.md](database.md) §3). A mesh has real alpha and real geometry,
> can be rotated, and is scaled to real centimetres, so the segmentation problem no longer exists.
> The `BackgroundRemover` / `RoomStagingService` classes described below were **removed from the code**; only the `rembg` entry in
> `requirements.txt` and an empty `storage/cutouts/` folder remain. Keep this document as the "why we moved to 3D" story for the viva.

## What was asked

After the user selects a furniture category and uploads a room photo, show the
**same room photo** with the recommended furniture item visually placed
inside the detected empty floor space — not a separate product thumbnail,
but the actual product appearing to sit in the user's own room. The user's
original photo must never be altered/replaced by the composite.

## Short answer

**Not possible with the current product catalog images.** The pipeline to do
this was fully built and works correctly — the blocker is the source data,
not the code.

## What was built (and works)

1. `BackgroundRemover` (`app/services/background_remover.py`) — uses `rembg`
   (U2-Net, pretrained) to strip the background off a product photo, cached
   per product so it only runs once.
2. `RoomStagingService` (`app/services/room_staging_service.py`) — takes the
   background-removed cutout, scales it to fit the largest detected
   placeable (empty floor) zone from `RoomAnalyser`, anchors it to the floor,
   adds a soft drop shadow, and composites it onto a **copy** of the room
   photo (the original upload on disk is never touched).
3. Wired into `image_processor.py` — for the top-3 CLIP-recommended
   products, a staged preview image is generated and returned as
   `staged_image_url` alongside each recommendation.
4. Confirmed end-to-end via a real API call — the endpoint runs, returns
   staged image URLs, and files are written to `backend/storage/processed/`.

## Why it doesn't actually work

The composited output was visually checked and is wrong. Tracing the cause:

- Catalog images (`frontend/assets/images/**/*.jpg`) are **not** isolated
  product photos on a plain background — they are full interior-design stock
  photos. Example: `bedroom/vanities/vanities_modern_08.jpg` (product
  "Vanities — Modern #08") shows an entire decorated bedroom containing a
  vanity, a wardrobe, **and** a sofa, all in one frame.
- Background removal has no way to know "the vanity is the product, the sofa
  is not" — it just segments visually distinct foreground objects. On this
  image it pulled out *both* the vanity and the unrelated sofa as one cutout.
- Pasting that cutout into another room photo produces a nonsensical result:
  a stray sofa-shaped fragment floating next to a vanity, at whatever scale
  happens to fit the target zone, with no relationship to the actual room.
- This isn't a one-off bad image — spot-checking further catalog photos
  shows the same pattern (they're a licensed/scraped interior-photography
  dataset, not product photography). So the failure isn't fixable by
  patching the background-removal logic; the source images fundamentally
  aren't a match for this feature's requirements.

## What would make it possible

Any one of these would unblock it — none of them are a code change to what
already exists here:

1. **Re-source the catalog** with actual product photography: one item per
   image, plain/white or transparent background (the norm for e-commerce
   product photos). This is a data-acquisition task, not an engineering one.
2. **Manually crop/isolate** the ~480 existing images down to just the
   product — realistically not feasible by hand at this scale, and the
   result quality would depend entirely on how cleanly each item can be
   separated from its scene.
3. **Switch technique**: instead of cutout-and-paste, use an image
   generation model (e.g. a diffusion inpainting model, prompted with the
   product's style/category) to *generate* a plausible furniture item
   directly inside the empty zone of the room photo, rather than needing an
   isolated cutout at all. This sidesteps the bad-source-image problem
   entirely, but is a materially bigger feature: needs a diffusion model
   (GPU), careful prompt engineering per product, and won't guarantee the
   generated item visually matches the specific catalog product (so it
   becomes "a plausible-looking sofa" rather than "this exact product").

## Recommendation

Keep the already-working, already-tested approach: show the top CLIP-matched
products as **separate cards** below the (unmodified) room photo, each
linking to the real product. This delivers the actual value — "here's
furniture that suits your room" — without depending on data quality problems
in the catalog that are outside this project's control at this stage.

The staging code (`BackgroundRemover`, `RoomStagingService`, and the
`staged_image_url` wiring) is left in the codebase, disabled by not being
called from the frontend result rendering — it can be revisited later if the
catalog is ever re-sourced with real product photography.
