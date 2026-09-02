"""
Order routes — guest checkout (no accounts).

POST /api/orders                → place an order (COD or EasyPaisa)
GET  /api/orders/by-phone/{ph}  → look up orders by phone number (order-status lookup)
"""

import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy.orm import Session

from app.db.models import Order, Product
from app.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/orders", tags=["orders"])

PAYMENT_METHODS = {"cod", "easypaisa"}


class OrderItemIn(BaseModel):
    product_id: int
    quantity: int = 1


class OrderCreate(BaseModel):
    customer_name:  str
    customer_email: EmailStr
    customer_phone: str
    payment_method: str
    items:          list[OrderItemIn]

    @field_validator("customer_phone")
    @classmethod
    def _normalize_phone(cls, v: str) -> str:
        digits = re.sub(r"\D", "", v)
        if len(digits) < 10:
            raise ValueError("Phone number must have at least 10 digits.")
        return digits

    @field_validator("payment_method")
    @classmethod
    def _validate_payment(cls, v: str) -> str:
        v = v.lower().strip()
        if v not in PAYMENT_METHODS:
            raise ValueError(f"payment_method must be one of {sorted(PAYMENT_METHODS)}")
        return v


class OrderItemOut(BaseModel):
    product_id: int
    name:       str
    price:      float
    quantity:   int


class OrderOut(BaseModel):
    id:              int
    customer_name:   str
    customer_email:  str
    customer_phone:  str
    payment_method:  str
    items:           list[dict]
    total_amount:    float
    status:          str

    model_config = {"from_attributes": True}


@router.post("", response_model=OrderOut, summary="Place a new order")
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item.")

    resolved_items: list[dict] = []
    total = 0.0
    for entry in payload.items:
        product = db.query(Product).filter(Product.id == entry.product_id).first()
        if product is None:
            raise HTTPException(status_code=404, detail=f"Product {entry.product_id} not found.")
        qty = max(1, entry.quantity)
        resolved_items.append({
            "product_id": product.id,
            "name": product.name,
            "price": product.price,
            "quantity": qty,
        })
        total += product.price * qty

    order = Order(
        customer_name=payload.customer_name,
        customer_email=payload.customer_email,
        customer_phone=payload.customer_phone,
        payment_method=payload.payment_method,
        items=resolved_items,
        total_amount=total,
        status="pending",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    logger.info("Order #%s placed by %s (%s) via %s — Rs.%.0f",
                order.id, order.customer_name, order.customer_phone,
                order.payment_method, order.total_amount)
    return order


@router.get("/by-phone/{phone}", response_model=list[OrderOut], summary="Look up orders by phone number")
def get_orders_by_phone(phone: str, db: Session = Depends(get_db)):
    digits = re.sub(r"\D", "", phone)
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Enter a valid phone number.")
    orders = (
        db.query(Order)
        .filter(Order.customer_phone == digits)
        .order_by(Order.created_at.desc())
        .all()
    )
    return orders
