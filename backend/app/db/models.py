"""
SQLAlchemy models — PostgreSQL.

No user accounts: checkout is guest-only (name, email, phone + payment method
captured directly on the order), per product decision.
"""

from datetime import datetime, timezone

from sqlalchemy import Column, DateTime, Float, Integer, String, Text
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
    created_at    = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))


class Order(Base):
    __tablename__ = "orders"

    id              = Column(Integer, primary_key=True, autoincrement=True)
    customer_name   = Column(String(200), nullable=False)
    customer_email  = Column(String(200), nullable=False)
    customer_phone  = Column(String(50), nullable=False)
    payment_method  = Column(String(50), nullable=False)   # e.g. "cod", "card"
    items           = Column(JSONB, nullable=False)        # [{product_id, name, price, qty}, ...]
    total_amount    = Column(Float, nullable=False)
    status          = Column(String(30), nullable=False, default="pending")
    created_at      = Column(DateTime(timezone=True), default=lambda: datetime.now(timezone.utc))
