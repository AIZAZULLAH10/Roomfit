"""
Recommendation Service — visual furniture matching via CLIP embeddings.

No training data exists (no labeled "room -> best furniture" pairs), so this
uses transfer learning instead: a pretrained CLIP model embeds the room photo
and every catalog product photo into the same vector space, then ranks
products by cosine similarity to the room. Embeddings for the ~480 catalog
images are computed once and cached to disk (backend/storage/clip_cache.npz).
"""

import logging
from pathlib import Path

import numpy as np
from PIL import Image

from app.db.models import Product
from app.db.session import SessionLocal
from app.services.clip_service import ClipService

logger = logging.getLogger(__name__)

_CACHE_PATH = Path(__file__).resolve().parents[2] / "storage" / "clip_cache.npz"
_FRONTEND_ROOT = Path(__file__).resolve().parents[3] / "frontend"


class RecommendationService:
    def __init__(self, clip_service: ClipService) -> None:
        self._clip = clip_service
        self._product_ids: np.ndarray | None = None
        self._embeddings: np.ndarray | None = None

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
        for p in products:
            path = self._resolve_image_path(p.image_url)
            if path is None or not path.exists():
                continue
            try:
                images.append(Image.open(path))
                valid_ids.append(p.id)
            except Exception as exc:
                logger.warning("RecommendationService: could not open %s: %s", path, exc)

        embeddings = self._clip.embed_images(images)
        self._product_ids = np.array(valid_ids, dtype=int)
        self._embeddings = embeddings

        _CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        np.savez(_CACHE_PATH, product_ids=self._product_ids, embeddings=self._embeddings)
        logger.info("RecommendationService: cached %d embeddings to %s", len(valid_ids), _CACHE_PATH)

    def _try_load_cache(self, expected_count: int) -> bool:
        if not _CACHE_PATH.exists():
            return False
        try:
            data = np.load(_CACHE_PATH)
            ids = data["product_ids"]
            embs = data["embeddings"]
            if len(ids) == 0 or abs(len(ids) - expected_count) > 5:
                # catalog size drifted noticeably — rebuild to stay in sync
                return False
            self._product_ids = ids
            self._embeddings = embs
            return True
        except Exception as exc:
            logger.warning("RecommendationService: cache load failed, will rebuild: %s", exc)
            return False

    def _resolve_image_path(self, image_url: str) -> Path | None:
        # image_url looks like "./assets/images/bedroom/beds/beds_modern_01.jpg"
        rel = image_url.lstrip("./")
        return _FRONTEND_ROOT / rel

    # ── Recommendation ───────────────────────────────────────────────────

    def recommend(self, room_image, top_k: int = 8, category: str | None = None) -> list[dict]:
        """
        room_image: PIL.Image (RGB) of the uploaded room (or a cropped
        placeable zone). Returns the top_k most visually-similar catalog
        products, each with a similarity score in [0, 1].
        """
        if self._embeddings is None:
            self.ensure_catalog_embeddings()
        if self._embeddings is None or len(self._embeddings) == 0:
            return []

        room_vec = self._clip.embed_image(room_image)
        sims = self._embeddings @ room_vec  # cosine sim (vectors are unit-normalized)

        order = np.argsort(-sims)
        ids_in_order = self._product_ids[order]
        sims_in_order = sims[order]

        db = SessionLocal()
        try:
            results: list[dict] = []
            seen_subcats: set[str] = set()
            for pid, score in zip(ids_in_order, sims_in_order):
                product = db.query(Product).filter(Product.id == int(pid)).first()
                if product is None:
                    continue
                if category and product.category != category:
                    continue
                # keep results diverse — avoid 8 near-identical sofas
                if product.subcategory in seen_subcats:
                    continue
                seen_subcats.add(product.subcategory)

                results.append({
                    "id": product.id,
                    "name": product.name,
                    "category": product.category,
                    "subcategory": product.subcategory,
                    "price": product.price,
                    "image_url": product.image_url,
                    "similarity": round(float(score), 4),
                })
                if len(results) >= top_k:
                    break
            return results
        finally:
            db.close()
