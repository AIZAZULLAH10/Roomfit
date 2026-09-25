"""
SQLAlchemy models — PostgreSQL.

No user accounts: checkout is guest-only (name, email, phone + payment method
captured directly on the order), per product decision.
"""

from datetime import datetime, timezone

from sqlalchemy import Boolean, Column, DateTime, Float, Integer, LargeBinary, SmallInteger, String, Text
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
    # GLB for 3D room placement; null when the subcategory has no model yet
    model_url     = Column(Text, nullable=True)
    # Colour bucket ("Beige") and the swatch it was read from ("#C5B5A4"),
    # both derived from the product's render at seed time. The bucket is what
    # a shopper filters by; the hex is what the swatch is painted, so the
    # control shows the real colour rather than a stand-in for the word.
    color         = Column(String(30), nullable=True, index=True)
    color_hex     = Column(String(7), nullable=True)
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


class Order(Base):
    __tablename__ = "orders"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    customer_name   = Column(String(200), nullable=False)
    customer_email  = Column(String(200), nullable=False)
    customer_phone  = Column(String(50), nullable=False)
    payment_method  = Column(String(50), nullable=False)   # "cod" or "nayapay"
    # "cod" pay on delivery | "awaiting" transfer claimed, not yet checked |
    # "paid" admin matched it to the account | "rejected" could not be matched |
    # "unpaid" older orders from before payments were tracked.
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
