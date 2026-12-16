"""
The furniture the catalog is built from: what each type is, and how big.

Products used to be defined by the folder their photograph sat in. The catalog
is now 3D models instead, dropped into `frontend/assets/images/<Type>/`, so the
folder gives the broad type and the filename gives the rest.

Two things have to be declared here rather than read from the meshes.

Size, because it is not in the files. Every model in the set is exported
scaled to fit a 100cm box — sofas measure 100cm along X, beds 100cm along Z,
whatever they are in reality. Proportions survive, absolute scale does not, so
a mesh used as-is renders as a one-metre toy standing in the room. Each type
therefore carries the real dimensions its meshes are fitted to.

Price, because a 3D model has none. Prices are derived from type and size so
they stay consistent and plausible across a growing catalog, and so two sofas
of different sizes do not cost the same.

Adding a type is one entry here plus a folder of models; nothing else needs to
change.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final


@dataclass(frozen=True)
class FurnitureType:
    """A product type: how it is displayed, how big it is, what it costs."""

    #: Human-readable type shown to shoppers ("Sofa", "Bed").
    label: str
    #: Catalog subcategory, matching the vocabulary the rest of the app uses.
    subcategory: str
    #: Room category the type belongs to.
    category: str
    #: Real size in cm as (x, z, y) = (width, depth, height), the same order
    #: `glb_geometry.mesh_dimensions_cm` reports, so the two compare directly.
    #: For a sofa the long axis is X; for a bed it is Z.
    size_cm: tuple[float, float, float]
    #: Price in PKR for a piece of exactly `size_cm`. Models larger or smaller
    #: than that are priced proportionally.
    base_price: float
    #: Whether a mesh lying the wrong way round for this type is turned a
    #: quarter turn before it is sized. Off for the original types so their
    #: output stays exactly as it was; on for the types added later, where a
    #: few meshes were exported long-side-on to the wrong axis.
    auto_orient: bool = False


#: Subtype keywords matched against the filename, most specific first. A
#: "Contemporary Beige Fabric Sectional" is a sectional, not a sofa, and is
#: half a metre deeper — which changes both what it costs and whether it fits.
#: Order matters: the first match wins, so compound names are listed before
#: the words they contain. "Coffee Table" must be tested before "table" or a
#: 45cm coffee table is priced and scaled as a 76cm dining table.
_SUBTYPE_KEYWORDS: Final[tuple[tuple[str, str], ...]] = (
    ("sectional", "sectionals"),
    ("loveseat", "loveseats"),
    ("daybed", "daybeds"),
    ("coffee table", "coffee_tables"),
    ("console table", "consoles"),
    ("side table", "end_tables"),
    ("end table", "end_tables"),
    ("bedside", "nightstands"),
    ("nightstand", "nightstands"),
    ("dining table", "dining_tables"),
    ("desk", "desks"),
)

#: Drop-folder path (case-insensitive, relative to the drop root) -> the type
#: its models default to. Nested folders are written with a slash.
FOLDER_TYPES: Final[dict[str, str]] = {
    "sofas": "sofas",
    "beds": "beds",
    "tables": "dining_tables",
    "chairs": "dining_chairs",
    "wardrobes": "wardrobes",
    "desks": "desks",
    # Second batch. A folder here is a loose grouping, not a room: the
    # filename decides the type, and these are only the fallback.
    "v2/tables": "end_tables",
    "v2/office": "office_chairs",
}

#: Filename keywords that apply only inside one folder, checked before the
#: general list. The same word means different things in different folders:
#: "table" in the outdoor folder is a garden table, and "sofa" there is an
#: outdoor sofa, not a living-room one.
FOLDER_KEYWORDS: Final[dict[str, tuple[tuple[str, str], ...]]] = {
    "v2/outdoor": (
        ("coffee table", "outdoor_coffee_tables"),
        ("dining table", "outdoor_dining_tables"),
        ("dining chair", "outdoor_chairs"),
        ("folding chair", "outdoor_chairs"),
        ("armchair", "outdoor_armchairs"),
        ("chaise", "chaise_lounges"),
        ("daybed", "outdoor_daybeds"),
        ("bench", "outdoor_benches"),
        ("sofa", "outdoor_sofas"),
    ),
    "v2/cabints": (
        ("tv stand", "tv_stands"),
        ("sideboard", "sideboards"),
        ("bookshelf", "bookshelves"),
        ("shelving", "bookshelves"),
        ("kitchen cabinet", "kitchen_sets"),
        ("kitchen island", "kitchen_islands"),
        ("side table", "end_tables"),
        ("desk", "desks"),
    ),
    "v2/office": (
        ("desk", "desks"),
        ("chair", "office_chairs"),
    ),
}

#: Whole-name decisions for models a keyword cannot place. Lowercase, matched
#: against the start of the cleaned filename.
NAME_OVERRIDES: Final[dict[str, str]] = {
    "modern wood & grey bar": "bars",
    # Same mesh filed in two folders; the proportions (a tall, square top) say
    # side table, not garden table.
    "ornate black metal table": "end_tables",
}

#: Every type the catalog can hold, keyed by subcategory.
TYPES: Final[dict[str, FurnitureType]] = {
    "sofas":         FurnitureType("Sofa",        "sofas",         "Living Room", (220.0,  95.0,  80.0), 145_000),
    "sectionals":    FurnitureType("Sectional",   "sectionals",    "Living Room", (280.0, 180.0,  85.0), 235_000),
    "loveseats":     FurnitureType("Loveseat",    "loveseats",     "Living Room", (150.0,  90.0,  80.0), 105_000),
    "beds":          FurnitureType("Bed",         "beds",          "Bedroom",     (160.0, 200.0, 110.0), 165_000),
    "daybeds":       FurnitureType("Daybed",      "daybeds",       "Bedroom",     (100.0, 200.0,  90.0),  95_000),
    "dining_tables": FurnitureType("Dining Table","dining_tables", "Dining Room", (180.0,  95.0,  76.0), 120_000),
    "coffee_tables": FurnitureType("Coffee Table","coffee_tables", "Living Room", (120.0,  65.0,  42.0),  48_000),
    "consoles":      FurnitureType("Console Table","consoles",     "Living Room", (120.0,  38.0,  80.0),  62_000),
    "end_tables":    FurnitureType("Side Table",  "end_tables",    "Living Room", ( 50.0,  50.0,  55.0),  26_000),
    "nightstands":   FurnitureType("Nightstand",  "nightstands",   "Bedroom",     ( 50.0,  40.0,  58.0),  28_000),
    "dining_chairs": FurnitureType("Dining Chair","dining_chairs", "Dining Room", ( 48.0,  55.0,  95.0),  32_000),
    "wardrobes":     FurnitureType("Wardrobe",    "wardrobes",     "Bedroom",     (150.0,  60.0, 210.0), 190_000),
    "desks":         FurnitureType("Desk",        "desks",         "Office",      (140.0,  70.0,  76.0),  75_000),

    # ── Second batch ────────────────────────────────────────────────────
    # Sizes are typical rather than measured: the meshes carry proportions only
    # (each is exported into a 100cm box), so the real size is the type's
    # typical size fitted to those proportions.
    "office_chairs": FurnitureType("Office Chair", "office_chairs", "Office",      ( 68.0,  68.0, 102.0),  48_000, True),
    "tv_stands":     FurnitureType("TV Stand",     "tv_stands",     "Living Room", (150.0,  40.0,  50.0),  65_000, True),
    "bookshelves":   FurnitureType("Bookshelf",    "bookshelves",   "Living Room", ( 90.0,  32.0, 180.0),  70_000, True),
    "sideboards":    FurnitureType("Sideboard",    "sideboards",    "Dining Room", (150.0,  42.0,  80.0), 105_000, True),
    "bars":          FurnitureType("Bar Unit",     "bars",          "Dining Room", (150.0,  60.0, 105.0), 120_000, True),
    # Despite the filenames ("Kitchen Cabinet") these are complete kitchen
    # layouts: worktops, sink, base and wall units in one mesh. Sized as a
    # single 90cm cabinet they would render as a doll's house.
    "kitchen_sets":     FurnitureType("Kitchen Set",     "kitchen_sets",     "Kitchen", (280.0, 200.0, 230.0), 350_000, True),
    "kitchen_islands":  FurnitureType("Kitchen Island",  "kitchen_islands",  "Kitchen", (140.0, 80.0, 90.0), 160_000, True),
    "outdoor_sofas":    FurnitureType("Outdoor Sofa",    "outdoor_sofas",    "Outdoor", (190.0, 85.0, 75.0), 150_000, True),
    "outdoor_armchairs":FurnitureType("Outdoor Armchair","outdoor_armchairs","Outdoor", ( 75.0, 78.0, 85.0),  55_000, True),
    "outdoor_benches":  FurnitureType("Outdoor Bench",   "outdoor_benches",  "Outdoor", (140.0, 45.0, 48.0),  45_000, True),
    "outdoor_daybeds":  FurnitureType("Outdoor Daybed",  "outdoor_daybeds",  "Outdoor", (190.0, 95.0, 60.0), 130_000, True),
    "chaise_lounges":   FurnitureType("Chaise Lounge",   "chaise_lounges",   "Outdoor", ( 70.0,170.0, 70.0),  75_000, True),
    "outdoor_chairs":   FurnitureType("Outdoor Chair",   "outdoor_chairs",   "Outdoor", ( 52.0, 58.0, 90.0),  30_000, True),
    "outdoor_dining_tables":  FurnitureType("Outdoor Dining Table",  "outdoor_dining_tables",  "Outdoor", (180.0, 90.0, 75.0), 115_000, True),
    "outdoor_coffee_tables":  FurnitureType("Outdoor Coffee Table",  "outdoor_coffee_tables",  "Outdoor", (110.0, 60.0, 40.0),  42_000, True),

    # ── Third batch: Amazon Berkeley Objects (scripts/abo_pipeline.py) ──
    # These meshes are authored at real size, so `size_cm` is never used to
    # scale them — only to price them and to sanity-check that a model's
    # measured size is plausible for the type it was classified as.
    # "chest_of_drawers" and "credenzas" match the names the layout service
    # already treats as wall pieces.
    "accent_chairs":    FurnitureType("Accent Chair",    "accent_chairs",    "Living Room", ( 75.0,  80.0,  80.0),  55_000),
    "ottomans":         FurnitureType("Ottoman",         "ottomans",         "Living Room", ( 80.0,  80.0,  45.0),  30_000),
    "chest_of_drawers": FurnitureType("Dresser",         "chest_of_drawers", "Bedroom",     (120.0,  45.0,  85.0),  95_000),
    "credenzas":        FurnitureType("Display Cabinet", "credenzas",        "Dining Room", ( 90.0,  40.0, 180.0), 110_000),
    "benches":          FurnitureType("Bench",           "benches",          "Entryway",    (120.0,  40.0,  48.0),  38_000),
    "shoe_cabinets":    FurnitureType("Shoe Cabinet",    "shoe_cabinets",    "Entryway",    ( 90.0,  35.0, 100.0),  45_000),
    "bar_stools":       FurnitureType("Bar Stool",       "bar_stools",       "Dining Room", ( 45.0,  45.0, 100.0),  22_000),
    "dressing_tables":  FurnitureType("Dressing Table",  "dressing_tables",  "Bedroom",     (100.0,  42.0, 140.0),  58_000),
}


def type_for(folder_name: str, filename: str) -> FurnitureType | None:
    """The type a model belongs to, from its folder and filename.

    The folder decides the family and the filename refines it, so a sectional
    filed under "Sofas" is still recognised as a sectional.
    """
    folder = folder_name.strip().lower()
    lowered = clean_name(filename).lower()

    # A whole-name decision beats any keyword.
    for prefix, subcategory in NAME_OVERRIDES.items():
        if lowered.startswith(prefix) and subcategory in TYPES:
            return TYPES[subcategory]

    # Keywords specific to this folder, then the general list. A folder with
    # no fallback type (no FOLDER_TYPES entry) still classifies by keyword,
    # and a file matching nothing is reported as unknown, not guessed at.
    for keyword, subcategory in FOLDER_KEYWORDS.get(folder, ()):
        if keyword in lowered and subcategory in TYPES:
            return TYPES[subcategory]

    base = FOLDER_TYPES.get(folder)
    if folder in FOLDER_KEYWORDS and base is None:
        return None
    if base is None:
        return None
    for keyword, subcategory in _SUBTYPE_KEYWORDS:
        if keyword in lowered and subcategory in TYPES:
            return TYPES[subcategory]
    return TYPES.get(base)


def price_for(furniture: FurnitureType, size_cm: tuple[float, float, float]) -> float:
    """Price a piece by how much floor it occupies relative to its type.

    Footprint rather than volume: a shopper reads a sofa's size as how much of
    the room it takes, and height barely moves the price of upholstery. The
    square root keeps the spread sane — a piece twice the area costs about 40%
    more, not double.
    """
    standard = furniture.size_cm[0] * furniture.size_cm[1]
    actual = size_cm[0] * size_cm[1]
    if standard <= 0 or actual <= 0:
        return float(furniture.base_price)
    ratio = (actual / standard) ** 0.5
    price = furniture.base_price * ratio
    return float(round(price / 500.0) * 500)


#: Words that say the file is a 3D model rather than describing the product.
_NOISE = re.compile(r"\b3d\s*model\b|\bglb\b|\bmodel\b", re.IGNORECASE)


def clean_name(filename_stem: str) -> str:
    """A display name from a model's filename.

    The source names are descriptive ("Beige Upholstered Wingback Bed 3D
    Model") but carry export noise, stray spacing and accents. The product name
    a shopper sees should read as furniture, not as a file.
    """
    name = _NOISE.sub(" ", filename_stem)
    # "Side Table (2)" is a second, different mesh of the same name; a bracketed
    # number reads as a file copy, so it becomes a numeral instead.
    name = re.sub(r"\s*\((\d+)\)\s*$",
                  lambda m: " " + {"2": "II", "3": "III", "4": "IV"}.get(m.group(1), m.group(1)), name)
    name = re.sub(r"[_]+", " ", name)
    name = re.sub(r"\s+", " ", name).strip(" -")
    return name or filename_stem.strip()


def looks_unnamed(name: str) -> bool:
    """Whether a name is an export id rather than a description.

    One model arrived as `rErHm3Y9fbi_h5wYM-J09`. Slugifying that produces a
    valid filename and a product called "Rerhm3y9fbi H5wym J09", which is
    worse than useless in a store — it looks like a bug. Detecting it lets the
    build flag it for renaming instead of shipping it.

    The test is deliberately loose: real furniture names are several words of
    letters, export ids are one token mixing digits and cases.
    """
    words = [w for w in re.split(r"[\s_-]+", name) if w]
    if len(words) >= 3 and all(w.isalpha() for w in words):
        return False
    digits = sum(c.isdigit() for c in name)
    return len(words) < 3 or digits >= 3


def slugify(text: str) -> str:
    """A filesystem- and URL-safe name.

    Every source filename contains spaces, several end in one, and at least one
    carries an accent — all of which need escaping in a URL and invite subtle
    breakage. Slugs avoid the question entirely.
    """
    import unicodedata

    normalised = unicodedata.normalize("NFKD", text)
    ascii_only = normalised.encode("ascii", "ignore").decode("ascii")
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", ascii_only).strip("-").lower()
    return slug or "model"
