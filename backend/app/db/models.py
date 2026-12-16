"""
SQLAlchemy models — PostgreSQL.

No user accounts: checkout is guest-only (name, email, phone + payment method
captured directly on the order), per product decision.
"""

from datetime import datetime, timezone

from sqlalchemy import (Boolean, CheckConstraint, Column, DateTime, Float, Index, Integer, LargeBinary, Numeric,
                        SmallInteger, String, Text, text)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB

from app.db.session import Base


class Product(Base):
    __tablename__ = "products"

    id            = Column(Integer, primary_key=True, autoincrement=True)
    name          = Column(String(200), nullable=False)
    category      = Column(String(100), nullable=False, index=True)     # e.g. "Living Room"
    subcategory   = Column(String(100), nullable=False, index=True)     # e.g. "sofas"
    price         = Column(Float, nullable=False)
    tags          = Column(ARRAY(String), nullable=False, default=list)
    image_url     = Column(Text, nullable=False)
    # Typical footprint in centimetres (one size per subcategory at seed time)
    width_cm      = Column(Float, nullable=True)    # left–right on the floor
    depth_cm      = Column(Float, nullable=True)    # front–back on the floor
    height_cm     = Column(Float, nullable=True)    # floor to top
    # Where those sizes came from: verified | model_measured | estimated |
    # manual (app/data/dimensions.py). Null when the product has no sizes.
    dims_source   = Column(String(20), nullable=True)
    # GLB for 3D room placement; null when the subcategory has no model yet
    model_url     = Column(Text, nullable=True)
    # Colour bucket ("Beige") and the swatch it was read from ("#C5B5A4"),
    # both derived from the product's render at seed time. The bucket is what
    # a shopper filters by; the hex is what the swatch is painted, so the
    # control shows the real colour rather than a stand-in for the word.
    color         = Column(String(30), nullable=True, index=True)
    color_hex     = Column(String(7), nullable=True)
    # Material and style as the source names them ("Walnut", "Mid-century
    # modern"). Null when the source does not say — the original catalogue
    # never did — rather than a guess, so nothing is filtered on a made-up
    # attribute.
    material      = Column(String(40), nullable=True)
    style         = Column(String(40), nullable=True)
    # Where the 3D model came from and its licence ("Amazon Berkeley
    # Objects", "CC BY 4.0"), so attribution can be shown with the product.
    # Full per-asset records are in storage/abo/registry.json.
    source        = Column(String(60), nullable=True)
    license       = Column(String(30), nullable=True)
    # Units on hand. NOT NULL: a product whose stock is unknown behaves
    # exactly like one that is out of stock, and "unknown" is not a state
    # worth carrying through every check. Orders decrement this and
    # cancellations restore it, so it tracks real events rather than sitting
    # as a display value.
    stock         = Column(Integer, nullable=False, default=0, server_default="0")
    # Hidden products stay in the database and on past orders, but drop out
    # of everything a shopper can reach. Deleting would orphan order rows
    # that reference them.
    is_hidden     = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at    = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Event(Base):
    """One recorded interaction, for the admin dashboard's charts.

    Deliberately a flat log rather than per-product counters: counters can
    only answer the question they were built for, while rows can be grouped
    by day, by product, or by referrer after the fact. The table is written
    far more than it is read, so it carries no foreign key — a product that
    is later removed should not take its history with it.
    """

    __tablename__ = "events"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    # "view" (product page), "click" (product card), "search", "visit"
    kind       = Column(String(20), nullable=False, index=True)
    product_id = Column(Integer, nullable=True, index=True)
    # The search text, for kind="search"
    query      = Column(String(120), nullable=True)
    # Where the visitor came from, for kind="visit" — a bare host, never a
    # full URL, so no query strings or paths from other sites are stored.
    referrer   = Column(String(120), nullable=True, index=True)
    path       = Column(String(200), nullable=True)
    created_at = Column(DateTime(timezone=True), index=True,
                        default=lambda: datetime.now(timezone.utc))


class Review(Base):
    """A shopper's star rating and comment on a product.

    Guest-only like checkout, so there is no user id. `client` is the address
    it came from, kept only to stop one connection posting the same review
    twice; it is never returned by any endpoint. `is_hidden` is the admin's
    moderation switch: hidden rows stay in the table but are not shown and do
    not count toward the average.
    """

    __tablename__ = "reviews"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    product_id = Column(Integer, nullable=False, index=True)
    author     = Column(String(60), nullable=False)
    rating     = Column(SmallInteger, nullable=False)
    comment    = Column(Text, nullable=False, default="")
    client     = Column(String(64), nullable=True, index=True)
    is_hidden  = Column(Boolean, nullable=False, default=False, server_default="false")
    created_at = Column(DateTime(timezone=True), index=True,
                        default=lambda: datetime.now(timezone.utc))


class Feedback(Base):
    """A shopper's verdict on one recommendation, and the room it was made for.

    The room's CLIP embedding is stored with the vote, because "bad" only
    means something in context: a dark sofa marked bad in a bright room says
    little about dark rooms. The recommender weighs each past vote by how
    similar that room is to the one being scanned now.

    No foreign keys and no user id: feedback is anonymous and guest-only, and
    a product removed later should not take the learning with it. One row per
    (upload, product); voting again replaces the row.
    """

    __tablename__ = "feedback"

    id             = Column(Integer, primary_key=True, autoincrement=True)
    upload_id      = Column(String(40), nullable=False, index=True)
    product_id     = Column(Integer, nullable=False, index=True)
    # +1 good, -1 bad
    vote           = Column(SmallInteger, nullable=False)
    # float32 CLIP vector of the room photo, or NULL when the scan is no
    # longer in memory (then the vote still counts, but only globally).
    room_embedding = Column(LargeBinary, nullable=True)
    created_at     = Column(DateTime(timezone=True), index=True,
                            default=lambda: datetime.now(timezone.utc))


class RoomLayout(Base):
    """A shopper's furniture arrangement in the 3D view of one scanned room.

    Keyed by the scan's upload id; saving again replaces it. The layout is the
    editor's own state ({room, zones, placements}) kept as JSON, because it is
    only ever read back whole by the page that wrote it.
    """

    __tablename__ = "room_layouts"

    id         = Column(Integer, primary_key=True, autoincrement=True)
    upload_id  = Column(String(40), nullable=False, unique=True, index=True)
    layout     = Column(JSONB, nullable=False)
    updated_at = Column(DateTime(timezone=True), index=True,
                        default=lambda: datetime.now(timezone.utc),
                        onupdate=lambda: datetime.now(timezone.utc))


class Order(Base):
    __tablename__ = "orders"
    # A Safepay payment (tracker) belongs to exactly one order. Enforced by the
    # database, not only by the code that happens to create trackers, so no
    # later bug or race can attach one payment to two orders. Partial: other
    # methods and orders without a payment have no such rule. Existing
    # databases get it from seed.ensure_order_indexes (create_all will not).
    __table_args__ = (
        Index("uq_orders_safepay_reference", "payment_reference", unique=True,
              postgresql_where=text("payment_method = 'safepay' AND payment_reference IS NOT NULL")),
    )

    id              = Column(Integer, primary_key=True, autoincrement=True)
    customer_name   = Column(String(200), nullable=False)
    customer_email  = Column(String(200), nullable=False)
    customer_phone  = Column(String(50), nullable=False)
    payment_method  = Column(String(50), nullable=False)   # "cod" or "safepay" (older rows: "nayapay", "jazzcash")
    # "cod" pay on delivery | "awaiting" online payment not yet confirmed |
    # "paid" the gateway confirmed it (Safepay: verified with Safepay itself) |
    # "rejected" a failed attempt, can be retried | "unpaid" older orders from
    # before payments were tracked | "refund_required" a verified payment on an
    # order that is cancelled or expired: the money is still with Safepay and
    # is refunded by hand. This system never makes a refund and never says one
    # was made.
    payment_status  = Column(String(20), nullable=False, default="unpaid", server_default="unpaid")
    # The transaction ID the customer quoted, so the admin can find the
    # transfer in the NayaPay app.
    payment_reference = Column(String(60), nullable=True, index=True)
    # Where the order goes. Nullable because rows placed before this column
    # existed have no address to backfill with; new orders always carry one.
    shipping_address = Column(Text, nullable=True)
    items           = Column(JSONB, nullable=False)        # [{product_id, name, price, qty}, ...]
    total_amount    = Column(Float, nullable=False)
    status          = Column(String(30), nullable=False, default="pending")
    created_at      = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
    # UC-12. The coupon that was applied and the rupees it took off, written
    # once when the order is placed. Null on every order placed without one
    # (and on every order that existed before coupons), whose total_amount is
    # exactly what it always was. total_amount is already the payable amount
    # AFTER the discount: payments, e-mails and revenue read only that.
    discount_code   = Column(String(32), nullable=True)
    discount_amount = Column(Numeric(12, 2), nullable=True)


class Coupon(Base):
    """A discount code (UC-12). Managed directly in the database; no admin screen.

    ``code`` is stored upper-case; lookups upper-case what the shopper typed,
    so matching is case-insensitive. ``discount_type`` is "percent" (value is
    1..100, a percentage of the subtotal) or "fixed" (value is rupees). There
    are deliberately no expiry dates, minimums, usage limits or eligibility
    rules (not in the approved requirements). ``is_active`` only lets a code be
    switched off without deleting it.
    """
    __tablename__ = "coupons"
    __table_args__ = (
        CheckConstraint("code ~ '^[A-Z0-9-]{3,32}$'", name="ck_coupons_code_format"),
        CheckConstraint("discount_type IN ('percent', 'fixed')", name="ck_coupons_type"),
        CheckConstraint("value > 0", name="ck_coupons_value_positive"),
        CheckConstraint("discount_type <> 'percent' OR value <= 100", name="ck_coupons_percent_max"),
    )

    id            = Column(Integer, primary_key=True, autoincrement=True)
    code          = Column(String(32), nullable=False, unique=True)
    discount_type = Column(String(10), nullable=False)
    value         = Column(Numeric(12, 2), nullable=False)
    is_active     = Column(Boolean, nullable=False, default=True, server_default=text("true"))
    created_at    = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
