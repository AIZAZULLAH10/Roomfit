# SmartRoomMatch — Guides Index

These guides describe the project **as it is in the code today**. They are written so
that any team member can explain, demo and defend every part of it in the FYP viva.

> Every statement here was checked against the source. Where something is an
> estimate, a placeholder, or not yet measured, the guide says so — an examiner
> trusts an honest limitation far more than a claim they can disprove.

## Reading order

| # | File | Read it to understand… |
|---|------|------------------------|
| 1 | [project.md](project.md) | What the product is, the problem, objectives, features, scope, limitations, future work |
| 2 | [architecture.md](architecture.md) | The big picture: components, the two main flows, design decisions and *why* |
| 3 | [computer-vision.md](computer-vision.md) | **The heart of the project** — how a photo becomes a metric floor plan and a 3D placement |
| 4 | [AI.md](AI.md) | Every AI/ML model used: what it does, why it was chosen, where it lives, its limits |
| 5 | [recommendation.md](recommendation.md) | How furniture is ranked: CLIP + colour + lighting + space + learned feedback |
| 6 | [backend.md](backend.md) | Backend module-by-module reference (FastAPI, services, security, errors) |
| 7 | [database.md](database.md) | PostgreSQL schema and the 3D catalog build pipeline |
| 8 | [frontend.md](frontend.md) | Frontend pages, components, 3D stage, state, design system |
| 9 | [API.md](API.md) | Every HTTP endpoint with request/response shapes |
| 10 | [setup-and-testing.md](setup-and-testing.md) | Install, configure, run, test, troubleshoot |
| 11 | [viva-qna.md](viva-qna.md) | **Likely examiner questions with model answers**, demo script, honest weak points |
| 12 | [glossary.md](glossary.md) | Plain-English definitions of every technical term |
| – | [ROOM_STAGING_FEASIBILITY.md](ROOM_STAGING_FEASIBILITY.md) | Why the old 2D "paste a photo into the room" idea failed and what replaced it |
| – | [legacy/](legacy/) | Superseded documents (30%-milestone era). Historical only — do not quote in the viva |
| – | [../dev-notes/](../dev-notes/README.md) | Developer notes for changing the code: code map, coordinate frames, conventions, known issues, change log |

## One-paragraph pitch (memorise this)

SmartRoomMatch lets a shopper upload **one photo of their room** and see furniture
**standing on their actual floor in 3D**, at the right size, with an honest verdict on whether it
**fits**. The backend segments the floor with a semantic model, recovers the camera's
geometry (exactly, from a printed ArUco marker, or approximately without one), measures the
free floor in **metres**, and ranks a 153-piece 3D catalog by style (CLIP), colour, lighting and
physical fit. A full guest-checkout store and an admin dashboard complete the product.

## Numbers worth knowing (verified from the repo)

| Fact | Value |
|------|-------|
| Catalog | 153 3D models (`.glb`), 26 furniture types, 7 room categories |
| Rooms | Living Room 61, Bedroom 36, Outdoor 21, Office 15, Dining Room 11, Kitchen 7, Bathroom 2 |
| Code size | ~13,000 lines Python (`backend/app` + `scripts`), ~1,100 lines of tests, ~6,200 lines JS/HTML, ~5,000 lines CSS |
| Automated tests | 112 collected: 111 pass, 1 stale (see [setup-and-testing.md](setup-and-testing.md)); plus a browser check of the scanner |
| Marker | ArUco `DICT_4X4_50`, printed black square **20 cm** (`MARKER_SIZE_CM`) |
| Models | YOLOv8n-seg, SegFormer-B0 (ADE20K), MiDaS-small, CLIP ViT-B/32, ResNet18 (custom), 3 LLMs |

## Keeping the guides honest

When you change behaviour, update the guide that owns it:

* pipeline order / geometry → `computer-vision.md`
* model or provider swapped → `AI.md`
* scoring weights / filters → `recommendation.md`
* new route or field → `API.md`
* new table / column → `database.md`
