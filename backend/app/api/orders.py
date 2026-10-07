"""
Order routes — guest checkout (no accounts).

POST /api/orders                → place an order (COD, NayaPay transfer or JazzCash)
GET  /api/orders/payment-info   → which online payments are on offer
GET  /api/orders/by-phone/{ph}  → look up orders by phone number (order-status lookup)
"""

import logging
import re

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Order, Product
from app.db.session import get_db
from app.api.payments import jazzcash_enabled
from app.services.mailer import send_order_confirmation

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/orders", tags=["orders"])

PAYMENT_METHODS = {"cod", "nayapay", "jazzcash"}

#: A NayaPay transaction ID is a run of letters, digits and dashes. The floor
#: rejects "123" and "paid"; nothing here can prove a transfer happened, only
#: the admin comparing it with the account can.
_REFERENCE = re.compile(r"^[A-Za-z0-9_-]{6,40}$")


class OrderItemIn(BaseModel):
    product_id: int
    quantity: int = 1


class OrderCreate(BaseModel):
    customer_name:  str
    customer_email: EmailStr
    customer_phone: str
    # Required: an order with nowhere to go is not an order. The frontend
    # gates on the same four fields, and this is the backstop for anything
    # that posts directly.
    shipping_address: str
    payment_method: str
    # Required for NayaPay: the ID of the transfer the customer just made.
    payment_reference: str | None = None
    items:          list[OrderItemIn]

    @model_validator(mode="after")
    def _reference_for_nayapay(self):
        ref = (self.payment_reference or "").strip()
        if self.payment_method == "nayapay":
            if not _REFERENCE.match(ref):
                raise ValueError(
                    "Enter the NayaPay transaction ID (6 to 40 letters or digits) "
                    "from your payment receipt.")
            self.payment_reference = ref
        else:
            self.payment_reference = None
        return self

    @field_validator("customer_name")
    @classmethod
    def _validate_name(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 2:
            raise ValueError("Please enter your full name.")
        return v

    @field_validator("shipping_address")
    @classmethod
    def _validate_address(cls, v: str) -> str:
        v = v.strip()
        if len(v) < 10:
            raise ValueError("Please enter a full delivery address.")
        return v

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
    shipping_address: str | None = None
    payment_method:  str
    payment_status:  str = "unpaid"
    payment_reference: str | None = None
    items:           list[dict]
    total_amount:    float
    status:          str
    # Whether the confirmation email actually went out. The order stands
    # either way, so the frontend tells the customer which happened rather
    # than promising an email that may never arrive.
    email_sent:      bool = False

    model_config = {"from_attributes": True}


class PaymentInfoOut(BaseModel):
    nayapay: dict | None = None
    # True when the JazzCash gateway is configured. Nothing else about it is
    # public: the browser is sent to the backend, which signs the request.
    jazzcash: bool = False


@router.get("/payment-info", response_model=PaymentInfoOut,
            summary="Where customers send a NayaPay payment")
def payment_info():
    s = get_settings()
    nayapay = None
    if s.NAYAPAY_NUMBER.strip():
        nayapay = {
            "number": s.NAYAPAY_NUMBER.strip(),
            "account_name": s.NAYAPAY_ACCOUNT_NAME.strip() or None,
        }
    return PaymentInfoOut(nayapay=nayapay, jazzcash=jazzcash_enabled())


@router.post("", response_model=OrderOut, summary="Place a new order")
def create_order(payload: OrderCreate, db: Session = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item.")

    if payload.payment_method == "jazzcash" and not jazzcash_enabled():
        raise HTTPException(status_code=400, detail="JazzCash is not available right now.")
    if payload.payment_method == "nayapay":
        if not get_settings().NAYAPAY_NUMBER.strip():
            raise HTTPException(status_code=400, detail="NayaPay is not available right now.")
        # One transfer pays for one order. Without this, a single receipt
        # could be quoted on every order the customer places.
        reused = (
            db.query(Order.id)
            .filter(Order.payment_method == "nayapay",
                    func.lower(Order.payment_reference) == payload.payment_reference.lower())
            .first()
        )
        if reused:
            raise HTTPException(
                status_code=409,
                detail="That transaction ID has already been used on another order.")

    resolved_items: list[dict] = []
    total = 0.0
    # Rows are locked for the duration of the transaction so two people
    # checking out the last unit cannot both succeed: the second waits, then
    # re-reads the decremented value and is refused.
    wanted: dict[int, int] = {}
    for entry in payload.items:
        wanted[entry.product_id] = wanted.get(entry.product_id, 0) + max(1, entry.quantity)

    for product_id, qty in wanted.items():
        product = (
            db.query(Product)
            .filter(Product.id == product_id)
            .with_for_update()
            .first()
        )
        if product is None:
            raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")
        if product.is_hidden:
            raise HTTPException(
                status_code=409,
                detail=f"“{product.name}” is no longer available.",
            )
        on_hand = int(product.stock or 0)
        if on_hand < qty:
            # 409, not 400: the request was well formed, the world changed.
            raise HTTPException(
                status_code=409,
                detail=(f"“{product.name}” is out of stock."
                        if on_hand == 0 else
                        f"Only {on_hand} left of “{product.name}” "
                        f"— you asked for {qty}."),
            )
        # The order is what consumes stock, so the decrement happens here and
        # commits in the same transaction as the order row.
        product.stock = on_hand - qty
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
        shipping_address=payload.shipping_address,
        payment_method=payload.payment_method,
        # Online payments start "awaiting": the order holds its stock while
        # the customer pays, and only a verified result marks it paid.
        payment_status="cod" if payload.payment_method == "cod" else "awaiting",
        payment_reference=payload.payment_reference,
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

    # After the commit, never before: the order is the record, and a mail
    # server that is down or misconfigured must not be able to undo it.
    email_sent = send_order_confirmation(order)

    result = OrderOut.model_validate(order)
    result.email_sent = email_sent
    return result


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
