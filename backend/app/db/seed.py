"""
Seeds the `products` table from the catalog manifest.

The catalog is 3D models. `scripts/build_catalog.py` reads the drop folders,
renames and rescales each mesh, and writes everything a product needs to
`storage/catalog_manifest.json`; this loads that into the database.

The two steps are separate because they fail differently. Building touches
hundreds of megabytes of geometry and takes minutes; seeding is a truncate and
an insert. Keeping them apart means a database reset does not re-process the
meshes, and a mesh change does not require a database to be reachable.

Run after building:
    python -m scripts.build_catalog
    python -m app.db.seed            # adds new products, keeps existing ones
    python -m app.db.seed --reset    # wipes and reloads everything (loses stock)
"""

import json
from pathlib import Path

from sqlalchemy import inspect, text

from app.data.colors import from_thumbnail
from app.db.models import Product
from app.db.session import Base, SessionLocal, engine

MANIFEST = Path(__file__).resolve().parents[2] / "storage" / "catalog_manifest.json"

#: Thumbnails produced by scripts/render_thumbnails_browser.py, which
#: screenshots the same <model-viewer> the site renders with.
#: A product needs a 2D image whatever else it has: the store grid, the cart
#: and CLIP ranking all work on images, and none of them can consume a mesh.
_THUMBNAIL_PREFIX = "./assets/thumbnails/"

_FRONTEND = Path(__file__).resolve().parents[3] / "frontend"


def ensure_dimension_columns() -> None:
    """Add dimension/model columns on existing DBs (create_all will not ALTER)."""
    inspector = inspect(engine)
    if "products" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("products")}
    with engine.begin() as conn:
        for col in ("width_cm", "depth_cm", "height_cm"):
            if col not in existing:
                conn.execute(text(f"ALTER TABLE products ADD COLUMN {col} DOUBLE PRECISION"))
        if "model_url" not in existing:
            conn.execute(text("ALTER TABLE products ADD COLUMN model_url TEXT"))
        if "color" not in existing:
            conn.execute(text("ALTER TABLE products ADD COLUMN color VARCHAR(30)"))
        if "color_hex" not in existing:
            conn.execute(text("ALTER TABLE products ADD COLUMN color_hex VARCHAR(7)"))
        if "stock" not in existing:
            conn.execute(text("ALTER TABLE products ADD COLUMN stock INTEGER"))
        # Backfill before tightening: an existing row with NULL stock would
        # fail the NOT NULL constraint otherwise.
        conn.execute(text("UPDATE products SET stock = 0 WHERE stock IS NULL"))
        conn.execute(text(
            "ALTER TABLE products ALTER COLUMN stock SET DEFAULT 0"))
        conn.execute(text(
            "ALTER TABLE products ALTER COLUMN stock SET NOT NULL"))
        if "is_hidden" not in existing:
            conn.execute(text(
                "ALTER TABLE products ADD COLUMN is_hidden BOOLEAN NOT NULL DEFAULT false"))


def ensure_order_columns() -> None:
    """Add order columns on existing DBs (create_all will not ALTER)."""
    inspector = inspect(engine)
    if "orders" not in inspector.get_table_names():
        return
    existing = {col["name"] for col in inspector.get_columns("orders")}
    with engine.begin() as conn:
        if "shipping_address" not in existing:
            conn.execute(text("ALTER TABLE orders ADD COLUMN shipping_address TEXT"))
        if "payment_status" not in existing:
            conn.execute(text("ALTER TABLE orders ADD COLUMN payment_status VARCHAR(20) NOT NULL DEFAULT 'unpaid'"))
            conn.execute(text("UPDATE orders SET payment_status = 'cod' WHERE payment_method = 'cod'"))
        if "payment_reference" not in existing:
            conn.execute(text("ALTER TABLE orders ADD COLUMN payment_reference VARCHAR(60)"))


def load_manifest() -> list[dict]:
    if not MANIFEST.exists():
        raise FileNotFoundError(
            f"{MANIFEST} not found — run `python -m scripts.build_catalog` first."
        )
    return json.loads(MANIFEST.read_text(encoding="utf-8"))


def build_products(entries: list[dict]) -> tuple[list[dict], list[str]]:
    """Turn manifest entries into rows, skipping any without a thumbnail.

    A product whose image is missing would render as a broken tile in the
    store and embed as noise in CLIP, so it is left out and reported rather
    than inserted and discovered later.
    """
    rows: list[dict] = []
    missing: list[str] = []
    for entry in entries:
        thumbnail = f"{_THUMBNAIL_PREFIX}{entry['subcategory']}/{entry['slug']}.png"
        thumbnail_path = _FRONTEND / thumbnail.lstrip("./")
        if not thumbnail_path.exists():
            missing.append(entry["slug"])
            continue
        # Read here rather than in build_catalog: the colour comes from the
        # render, and the render is produced after the catalogue is built.
        colour = from_thumbnail(thumbnail_path)
        rows.append({
            "color": colour.name if colour else None,
            "color_hex": colour.hex if colour else None,
            "name": entry["name"],
            "category": entry["category"],
            "subcategory": entry["subcategory"],
            "price": float(entry["price"]),
            "tags": [entry["subcategory"], entry["type"].lower(), "3d"],
            "image_url": thumbnail,
            "width_cm": float(entry["width_cm"]),
            "depth_cm": float(entry["depth_cm"]),
            "height_cm": float(entry["height_cm"]),
            "model_url": entry["model_url"],
        })
    return rows, missing


def seed(reset: bool = False) -> int:
    """Load the manifest into `products`.

    By default this only ADDS: a product already in the table (matched by its
    model file) is left exactly as it is, so its id, price, stock and hidden
    flag survive, and so do the reviews, feedback and orders that refer to it
    by id. Adding a folder of models is therefore safe to do on a live store.

    `reset=True` empties the table first and restarts the ids. That discards
    every stock count and breaks every stored product id, so it is opt-in.
    """
    Base.metadata.create_all(bind=engine)
    ensure_dimension_columns()

    rows, missing = build_products(load_manifest())
    if missing:
        print(
            f"warning: {len(missing)} product(s) have no thumbnail and were skipped — "
            "run `python -m scripts.render_thumbnails_browser`:"
        )
        for slug in missing[:10]:
            print(f"  {slug}")

    db = SessionLocal()
    try:
        if reset:
            db.execute(text("TRUNCATE TABLE products RESTART IDENTITY CASCADE"))
            db.commit()
            # Embeddings are keyed to product ids and sampled from the product
            # images; both change on a reseed, so the cache cannot survive it.
            cache = Path(__file__).resolve().parents[2] / "storage" / "clip_cache.npz"
            cache.unlink(missing_ok=True)

        if not reset:
            have = {url for (url,) in db.query(Product.model_url).all() if url}
            rows = [r for r in rows if r["model_url"] not in have]

        db.bulk_insert_mappings(Product, rows)
        db.commit()
        return len(rows)
    finally:
        db.close()


if __name__ == "__main__":
    import sys

    reset = "--reset" in sys.argv[1:]
    if reset:
        print("--reset: every product row, stock count and product id will be replaced.")
    count = seed(reset=reset)
    print(f"{'Seeded' if reset else 'Added'} {count} product(s) from {MANIFEST}")
