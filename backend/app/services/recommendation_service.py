"""
Recommendation Service — ranks catalog furniture for a specific room.

No training data exists (no labeled "room -> best furniture" pairs), so this
uses transfer learning: a pretrained CLIP model embeds the room photo and every
catalog product photo into the same vector space, and cosine similarity gives a
style match. Embeddings are computed once and cached to disk
(backend/storage/clip_cache.npz).

CLIP alone is not enough. It judges overall visual style, so on its own it
returns pieces that suit *a* room like this rather than *this* room, and it is
blind to whether an item physically fits. The final rank is therefore a blend:

    style    (CLIP)      — does it look like it belongs
    colour   (Lab)       — does it agree with the room's palette
    lighting             — does its tone suit the room's light
    space                — does its footprint fit the free floor

Weights are deliberate rather than tuned: style dominates because it is the
only signal validated against real furniture photography, while colour and
lighting refine within that. Space is scored, not just filtered, so a slightly
oversized piece can still appear when nothing else fits.
"""

import logging
from collections import OrderedDict
from pathlib import Path

import numpy as np
from PIL import Image

from app.db.models import Feedback, Product
from app.db.session import SessionLocal
from app.services.clip_service import ClipService
from app.services.room_style import (
    RoomStyle,
    colour_harmony_score,
    dominant_product_colour,
    lighting_score,
    compatibility,
)

logger = logging.getLogger(__name__)

#: Blend weights for the final score. Style leads because CLIP is the only
#: component trained on real imagery; the rest refine within its ranking.
#: Colour and lighting carry more than before: they now also gate the result
#: (see room_style.compatibility), so the ranking among what passes should
#: lean on them too.
W_STYLE = 0.35
W_COLOUR = 0.30
W_LIGHT = 0.20
W_SPACE = 0.15

#: How far learned feedback can move a score. A unanimous "bad" from similar
#: rooms subtracts this much from a 0-1 score, enough to sink a piece below
#: alternatives without overriding the hard filters.
W_FEEDBACK = 0.20

#: Every vote counts a little everywhere (the piece is disliked in general),
#: and counts more the more the voter's room resembled this one.
FEEDBACK_GLOBAL_WEIGHT = 0.30
#: Room similarity (CLIP cosine) mapped to 0-1 between these bounds.
ROOM_SIM_FLOOR = 0.60
ROOM_SIM_CEIL = 1.00
#: Prior pseudo-votes of zero. One stray vote should nudge, not decide.
FEEDBACK_PRIOR = 3.0
#: Scans remembered so a vote can find the room it was about.
_ROOM_MEMORY = 300

_ACTIVE: "RecommendationService | None" = None


def active_service() -> "RecommendationService | None":
    """The running recommender, for the feedback endpoint."""
    return _ACTIVE


_CACHE_PATH = Path(__file__).resolve().parents[2] / "storage" / "clip_cache.npz"

#: Bumped whenever cached colour/luma stop meaning what they used to, so an
#: old cache is rebuilt instead of silently scoring against stale values.
#: 2 = colour sampled from the mesh thumbnail for products that have a mesh.
_CACHE_VERSION = 2
_FRONTEND_ROOT = Path(__file__).resolve().parents[3] / "frontend"


class RecommendationService:
    def __init__(self, clip_service: ClipService) -> None:
        self._clip = clip_service
        self._product_ids: np.ndarray | None = None
        self._embeddings: np.ndarray | None = None
        # Dominant colour (BGR) and luminance per product, same row order
        # as `_embeddings`. Cached with them so a cold start costs one pass.
        self._colours: np.ndarray | None = None
        self._lumas: np.ndarray | None = None
        # upload_id -> room embedding, newest last.
        self._rooms: "OrderedDict[str, np.ndarray]" = OrderedDict()
        global _ACTIVE
        _ACTIVE = self

    # ── Feedback learning ───────────────────────────────────────────────

    def remember_room(self, upload_id: str | None, vec: np.ndarray) -> None:
        if not upload_id:
            return
        self._rooms[upload_id] = np.asarray(vec, dtype=np.float32)
        self._rooms.move_to_end(upload_id)
        while len(self._rooms) > _ROOM_MEMORY:
            self._rooms.popitem(last=False)

    def room_vector(self, upload_id: str) -> np.ndarray | None:
        return self._rooms.get(upload_id)

    def _feedback_scores(self, room_vec: np.ndarray, count: int) -> np.ndarray | None:
        """Learned adjustment per product, in [-1, 1]; None when nothing is known.

        This is preference learning on top of a frozen CLIP: no weights change,
        the evidence does. Each vote contributes its sign, weighted by how much
        the voting room resembled this one, and the sum is shrunk toward zero
        by a prior so a single vote cannot dominate:

            adj = sum(vote * w) / (sum(w) + prior)

        Good votes therefore raise a piece and bad votes lower it (a penalty),
        most strongly for rooms like the current one.
        """
        db = SessionLocal()
        try:
            rows = db.query(Feedback.product_id, Feedback.vote, Feedback.room_embedding).all()
        except Exception as exc:
            logger.warning("RecommendationService: feedback lookup failed: %s", exc)
            return None
        finally:
            db.close()
        if not rows:
            return None

        index = {int(pid): i for i, pid in enumerate(self._product_ids)}
        num = np.zeros(count, dtype=np.float64)
        den = np.zeros(count, dtype=np.float64)
        for pid, vote, blob in rows:
            i = index.get(int(pid))
            if i is None:
                continue
            w = FEEDBACK_GLOBAL_WEIGHT
            if blob:
                vec = np.frombuffer(blob, dtype=np.float32)
                if vec.shape == room_vec.shape:
                    sim = float(vec @ room_vec)
                    local = (sim - ROOM_SIM_FLOOR) / (ROOM_SIM_CEIL - ROOM_SIM_FLOOR)
                    w += (1.0 - FEEDBACK_GLOBAL_WEIGHT) * float(np.clip(local, 0.0, 1.0))
            num[i] += float(vote) * w
            den[i] += w
        if not den.any():
            return None
        return (num / (den + FEEDBACK_PRIOR)).astype(np.float32)

    # ── Catalog embedding cache ─────────────────────────────────────────

    def ensure_catalog_embeddings(self) -> None:
        """Loads cached embeddings if valid, otherwise (re)builds them."""
        db = SessionLocal()
        try:
            products = db.query(Product).order_by(Product.id).all()
        finally:
            db.close()

        if not products:
            logger.warning("RecommendationService: no products in catalog — nothing to embed.")
            self._product_ids = np.array([], dtype=int)
            self._embeddings = np.zeros((0, 512))
            return

        if self._try_load_cache(expected_count=len(products)):
            logger.info("RecommendationService: loaded %d cached catalog embeddings.", len(products))
            return

        logger.info("RecommendationService: building catalog embeddings for %d products (first run, ~1-2 min on CPU)...", len(products))
        images: list[Image.Image] = []
        valid_ids: list[int] = []
        colours: list[tuple[float, float, float]] = []
        lumas: list[float] = []
        for p in products:
            path = self._resolve_image_path(p.image_url)
            if path is None or not path.exists():
                continue
            try:
                image = Image.open(path).convert("RGB")
                images.append(image)
                valid_ids.append(p.id)
                # Sampled small: the dominant colour is a coarse statistic and
                # full-resolution clustering over the catalog is far slower.
                # The product image is a render of the mesh itself, so its
                # colour is the colour that lands in the room. This used to
                # need a separate lookup, when photographed products borrowed
                # a mesh that looked nothing like them.
                colour, luma = dominant_product_colour(
                    np.asarray(image.resize((96, 96)))
                )
                colours.append(colour)
                lumas.append(luma)
            except Exception as exc:
                logger.warning("RecommendationService: could not open %s: %s", path, exc)

        embeddings = self._clip.embed_images(images)
        self._product_ids = np.array(valid_ids, dtype=int)
        self._embeddings = embeddings
        self._colours = np.array(colours, dtype=np.float32)
        self._lumas = np.array(lumas, dtype=np.float32)

        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        np.savez(
            _CACHE_PATH,
            product_ids=self._product_ids,
            embeddings=self._embeddings,
            colours=self._colours,
            lumas=self._lumas,
            version=np.array(_CACHE_VERSION),
        )
        logger.info("RecommendationService: cached %d embeddings to %s", len(valid_ids), _CACHE_PATH)

    def _try_load_cache(self, expected_count: int) -> bool:
        if not _CACHE_PATH.exists():
            return False
        try:
            data = np.load(_CACHE_PATH)
            ids = data["product_ids"]
            embs = data["embeddings"]
            if len(ids) == 0 or abs(len(ids) - expected_count) > 5:
                return False
            cached = {int(x) for x in ids.tolist()}
            db = SessionLocal()
            try:
                live = {int(r[0]) for r in db.query(Product.id).all()}
            finally:
                db.close()
            if not cached or not live or len(cached & live) < max(1, int(0.8 * len(live))):
                logger.info("RecommendationService: CLIP cache IDs do not match the catalog — rebuilding.")
                return False
            # Colour data was added after the first cache format; a cache
            # without it is still usable for style, so rebuild rather than
            # discard only when it is absent.
            if "colours" not in data or len(data["colours"]) != len(ids):
                logger.info("RecommendationService: cache predates colour data — rebuilding.")
                return False
            version = int(data["version"]) if "version" in data.files else 0
            if version != _CACHE_VERSION:
                logger.info(
                    "RecommendationService: cache colour format is v%s, need v%s — rebuilding.",
                    version, _CACHE_VERSION,
                )
                return False
            self._product_ids = ids
            self._embeddings = embs
            self._colours = data["colours"]
            self._lumas = data["lumas"]
            return True
        except Exception as exc:
            logger.warning("RecommendationService: cache load failed, will rebuild: %s", exc)
            return False

    def _resolve_image_path(self, image_url: str) -> Path | None:
        # image_url looks like "./assets/images/bedroom/beds/beds_modern_01.jpg"
        rel = image_url.lstrip("./")
        return _FRONTEND_ROOT / rel

    # ── Recommendation ───────────────────────────────────────────────────

    def recommend(
        self,
        room_image,
        top_k: int = 8,
        category: str | None = None,
        *,
        subcategory: str | None = None,
        max_price: float | None = None,
        color: str | None = None,
        diverse: bool = True,
        room_style: RoomStyle | None = None,
        zone_area_cm2: float | None = None,
        zone_aspect: float | None = None,
        report: dict | None = None,
        upload_id: str | None = None,
    ) -> list[dict]:
        """
        room_image: PIL.Image (RGB) of the uploaded room (or a cropped
        placeable zone). Returns the top_k best-matching catalog products.

        With a `room_style`, pieces that clash with the room's colours or
        light are removed, not merely ranked lower: dark furniture in a dark
        room, or a colour unrelated to every surface. If the shopper asked
        for a specific `color` that request wins and the gate is skipped.
        `report`, when given, is filled with how many were removed and why,
        so the caller can tell "nothing suits this room" from "nothing exists".

        `room_style` adds colour and lighting to the ranking; without it the
        result is style-only, which is what CLIP gives on its own.
        `zone_area_cm2` adds a footprint term, so pieces that would swamp the
        free floor rank below ones that suit it; `zone_aspect` stands in for
        it when the room could not be measured.

        `subcategory`, `max_price` and `color` are the shopper's own
        constraints, not signals to be weighed: someone who asked for a beige
        sofa under Rs. 150,000 does not want a beautifully matched grey
        armchair. They filter rather than score, so nothing outside them can
        be surfaced by a strong style match. Colour in particular would
        otherwise be fought over by the room-palette term, which exists to
        match furniture *to the room* and would happily override the request.

        diverse=True keeps at most one product per subcategory (store-style mix).
        diverse=False returns the full ranking so a later fit filter can pick
        the sofa that actually fits rather than the first sofa.
        """
        if self._embeddings is None:
            self.ensure_catalog_embeddings()
        if self._embeddings is None or len(self._embeddings) == 0:
            return []

        room_vec = self._clip.embed_image(room_image)
        sims = self._embeddings @ room_vec  # cosine sim (vectors are unit-normalized)

        scores, breakdown = self._blend_scores(
            sims, room_style, zone_area_cm2, zone_aspect
        )
        self.remember_room(upload_id, room_vec)
        learned = self._feedback_scores(room_vec, len(sims))
        if learned is not None:
            scores = scores + W_FEEDBACK * learned
            breakdown["feedback"] = learned

        order = np.argsort(-scores)

        gate_active = (
            room_style is not None and not color
            and self._colours is not None and len(self._colours) == len(sims)
        )
        removed = {"lighting": 0, "colour": 0}
        out_of_stock = 0

        db = SessionLocal()
        try:
            results: list[dict] = []
            seen_subcats: set[str] = set()
            for row in order:
                pid = int(self._product_ids[row])
                product = db.query(Product).filter(Product.id == pid).first()
                if product is None:
                    continue
                if category and product.category != category:
                    continue
                # Hard constraints: the shopper asked for these explicitly.
                if subcategory and product.subcategory != subcategory:
                    continue
                if max_price is not None and float(product.price) > max_price:
                    continue
                if color and (product.color or "") != color:
                    continue
                # A hidden product must not reach a shopper by any route,
                # and the scanner is a route. Nor should one with nothing on
                # the shelf — recommending it only produces a refusal later.
                if getattr(product, "is_hidden", False):
                    continue
                if int(getattr(product, "stock", 0) or 0) <= 0:
                    # Counted only here, after the shopper's own filters, so it
                    # means "matched what you asked for but has none in stock".
                    out_of_stock += 1
                    continue
                # Checked last so the counts only cover products that would
                # otherwise have been shown.
                if gate_active:
                    ok, why = compatibility(self._colours[row], float(self._lumas[row]), room_style)
                    if not ok:
                        removed[why] += 1
                        continue
                # keep results diverse — avoid 8 near-identical sofas
                if diverse:
                    if product.subcategory in seen_subcats:
                        continue
                    seen_subcats.add(product.subcategory)

                rec = _product_as_rec(product, float(sims[row]))
                rec["match_score"] = round(float(scores[row]), 4)
                rec["match_reasons"] = {k: round(float(v[row]), 4) for k, v in breakdown.items()}
                results.append(rec)
                if len(results) >= top_k:
                    break
            if report is not None:
                report.update(removed_lighting=removed["lighting"],
                              removed_colour=removed["colour"],
                              out_of_stock=out_of_stock)
            if not results and sum(removed.values()) > 0:
                # The catalogue has matching pieces; the room ruled them all
                # out. The plain fallback below would return exactly the
                # clashing furniture the gate just removed.
                logger.info(
                    "RecommendationService: every candidate clashed with the room "
                    "(lighting=%d colour=%d) — returning none.",
                    removed["lighting"], removed["colour"],
                )
                return []
            if not results:
                logger.warning(
                    "RecommendationService: CLIP ranking produced 0 catalog hits "
                    "(category=%s) — falling back to live products.",
                    category,
                )
                results = _fallback_catalog(
                    db, category, top_k, subcategory=subcategory,
                    max_price=max_price, color=color,
                )
            else:
                logger.info("RecommendationService: returning %d products (category=%s)", len(results), category)
            return results
        finally:
            db.close()


    def _blend_scores(
        self,
        sims: np.ndarray,
        room_style: RoomStyle | None,
        zone_area_cm2: float | None,
        zone_aspect: float | None,
    ) -> tuple[np.ndarray, dict[str, np.ndarray]]:
        """Combine style, colour, lighting and footprint into one ranking.

        CLIP similarities occupy a narrow band (typically 0.15-0.35), so they
        are min-max normalised first; used raw, the other terms would swamp
        them entirely.
        """
        count = len(sims)
        style = _normalise(sims)
        breakdown: dict[str, np.ndarray] = {"style": style}
        total = W_STYLE * style
        weight = W_STYLE

        if room_style is not None and self._colours is not None and len(self._colours) == count:
            colour = np.array(
                [colour_harmony_score(c, room_style) for c in self._colours],
                dtype=np.float32,
            )
            light = np.array(
                [lighting_score(l, room_style) for l in self._lumas],
                dtype=np.float32,
            )
            breakdown["colour"] = colour
            breakdown["lighting"] = light
            total = total + W_COLOUR * colour + W_LIGHT * light
            weight += W_COLOUR + W_LIGHT

        space = self._space_scores(zone_area_cm2, zone_aspect, count)
        if space is not None:
            breakdown["space"] = space
            total = total + W_SPACE * space
            weight += W_SPACE

        return total / max(weight, 1e-6), breakdown

    def _space_scores(
        self,
        zone_area_cm2: float | None,
        zone_aspect: float | None,
        count: int,
    ) -> np.ndarray | None:
        """Score how well a footprint suits the free floor.

        With a calibrated room this compares real areas: a piece covering
        roughly a third of the open floor reads as well proportioned, far less
        looks lost and far more cannot be walked around.

        Without calibration there is no cm to compare against, so *shape* is
        used instead — a long narrow gap suits a sofa or console, a squarer one
        suits a table or armchair. Aspect ratio survives the missing scale,
        which is why it is the fallback rather than giving up on space entirely.

        Scored rather than filtered, so an oversized item still appears when the
        catalog offers nothing better.
        """
        has_area = bool(zone_area_cm2 and zone_area_cm2 > 0)
        has_aspect = bool(zone_aspect and zone_aspect > 0)
        if not has_area and not has_aspect:
            return None

        db = SessionLocal()
        try:
            rows = {
                int(pid): (width, depth)
                for pid, width, depth in db.query(
                    Product.id, Product.width_cm, Product.depth_cm
                ).all()
            }
        except Exception as exc:
            logger.warning("RecommendationService: footprint lookup failed: %s", exc)
            return None
        finally:
            db.close()

        ideal_coverage = 0.33
        scores = np.full(count, 0.5, dtype=np.float32)
        for i, pid in enumerate(self._product_ids):
            dims = rows.get(int(pid))
            if not dims or not dims[0] or not dims[1]:
                continue
            width, depth = float(dims[0]), float(dims[1])

            if has_area:
                coverage = (width * depth) / float(zone_area_cm2)
                scores[i] = float(
                    np.clip(1.0 - abs(coverage - ideal_coverage) / 0.8, 0.0, 1.0)
                )
            else:
                product_aspect = max(width, depth) / max(min(width, depth), 1e-6)
                # Compare in log space so "twice as elongated" is penalised the
                # same whichever way round the mismatch runs.
                mismatch = abs(np.log(product_aspect) - np.log(float(zone_aspect)))
                scores[i] = float(np.clip(1.0 - mismatch / 1.6, 0.0, 1.0))
        return scores


def _normalise(values: np.ndarray) -> np.ndarray:
    """Min-max to [0, 1]; a flat input maps to a neutral 0.5."""
    lo, hi = float(values.min()), float(values.max())
    if hi - lo < 1e-9:
        return np.full(len(values), 0.5, dtype=np.float32)
    return ((values - lo) / (hi - lo)).astype(np.float32)


def _product_as_rec(product: Product, score: float) -> dict:
    return {
        "id": product.id,
        "name": product.name,
        "category": product.category,
        "subcategory": product.subcategory,
        "price": product.price,
        "image_url": product.image_url,
        "similarity": round(float(score), 4),
        "width_cm": product.width_cm,
        "depth_cm": product.depth_cm,
        "height_cm": product.height_cm,
        "model_url": product.model_url,
        "color": product.color,
        "color_hex": product.color_hex,
        "stock": int(product.stock or 0),
    }


def _fallback_catalog(
    db, category: str | None, top_k: int, *,
    subcategory: str | None = None, max_price: float | None = None,
    color: str | None = None,
) -> list[dict]:
    """Plain catalogue rows when ranking produced nothing.

    The shopper's constraints are applied here too. A fallback that ignored
    them would answer a request for cheap sofas with expensive beds, which is
    worse than returning nothing.
    """
    q = db.query(Product).filter(Product.is_hidden.is_(False), Product.stock > 0)
    if category:
        q = q.filter(Product.category == category)
    if subcategory:
        q = q.filter(Product.subcategory == subcategory)
    if max_price is not None:
        q = q.filter(Product.price <= max_price)
    if color:
        q = q.filter(Product.color == color)
    rows = q.order_by(Product.id).limit(top_k).all()
    if not rows:
        # Nothing matched the request. Returning an unrelated product here
        # would read as "here is your beige sofa" for a grey bed, so the
        # caller is told there is nothing instead.
        return []
    return [_product_as_rec(p, 0.0) for p in rows]
