"""
Seeds the `products` table from frontend/assets/images/.

Folder layout:  assets/images/<room_folder>/<subcategory>/<subcategory>_<style>_<NN>.<ext>
Run once (or after adding new images):
    python -m app.db.seed
"""

import re
from pathlib import Path

from app.db.models import Product
from app.db.session import Base, SessionLocal, engine

# room folder name -> display category (matches the old static catalog's categories)
ROOM_CATEGORY = {
    "living_room":          "Living Room",
    "bedroom":               "Bedroom",
    "dining_room_kitchen":   "Dining Room",
    "home_office":           "Office",
    "outdoor":               "Outdoor",
}

# base price per subcategory (PKR) — deterministic placeholder pricing
BASE_PRICE = {
    "sofas": 89_000, "sectionals": 120_000, "coffee_tables": 22_000,
    "armchairs": 35_000, "tv_stands": 45_000, "end_tables": 15_000,
    "beds": 75_000, "wardrobes": 55_000, "nightstands": 18_000,
    "chest_of_drawers": 32_000, "vanities": 28_000,
    "dining_tables": 65_000, "dining_chairs": 28_000, "bar_stools": 16_000,
    "kitchen_islands": 70_000, "sideboards": 40_000,
    "office_chairs": 32_000, "desks": 40_000, "credenzas": 25_000, "filing_cabinets": 20_000,
    "patio_dining_sets": 45_000, "chaise_lounges": 20_000,
    "adirondack_chairs": 14_000, "hammocks": 12_000,
}

IMAGES_ROOT = Path(__file__).resolve().parents[3] / "frontend" / "assets" / "images"

_FILENAME_RE = re.compile(r"^(?P<subcat>.+)_(?P<style>[a-z]+)_(?P<idx>\d+)\.\w+$")


def _humanize(slug: str) -> str:
    return slug.replace("_", " ").title()


def build_products_from_images() -> list[dict]:
    rows: list[dict] = []
    for room_dir in sorted(IMAGES_ROOT.iterdir()):
        if not room_dir.is_dir() or room_dir.name not in ROOM_CATEGORY:
            continue
        category = ROOM_CATEGORY[room_dir.name]

        for subcat_dir in sorted(room_dir.iterdir()):
            if not subcat_dir.is_dir():
                continue
            subcategory = subcat_dir.name

            for img_path in sorted(subcat_dir.iterdir()):
                if img_path.suffix.lower() not in (".jpg", ".jpeg", ".png", ".webp"):
                    continue
                m = _FILENAME_RE.match(img_path.name)
                style = m.group("style") if m else "modern"
                idx   = m.group("idx") if m else "01"

                name = f"{_humanize(subcategory)} — {style.title()} #{idx}"
                price = BASE_PRICE.get(subcategory, 25_000) + (int(idx) - 1) * 500
                image_url = f"./assets/images/{room_dir.name}/{subcategory}/{img_path.name}"

                rows.append({
                    "name": name,
                    "category": category,
                    "subcategory": subcategory,
                    "price": float(price),
                    "tags": [subcategory, style, category.lower().replace(" ", "_")],
                    "image_url": image_url,
                })
    return rows


def seed(reset: bool = True) -> int:
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        if reset:
            db.query(Product).delete()
            db.commit()

        rows = build_products_from_images()
        db.bulk_insert_mappings(Product, rows)
        db.commit()
        return len(rows)
    finally:
        db.close()


if __name__ == "__main__":
    count = seed()
    print(f"Seeded {count} products from {IMAGES_ROOT}")
