"""
Order routes — guest checkout (no accounts).

POST /api/orders                → place an order (Cash on Delivery or Safepay)
GET  /api/orders/payment-info   → which online payments are on offer
GET  /api/orders/track          → status of one order, given its number AND phone
"""

import hmac
import logging
import re
import time
from datetime import datetime
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, EmailStr, Field, field_validator, model_validator
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Coupon, Order, Product
from app.db.session import get_db
from app.api.payments import reconcile as reconcile_safepay, safepay_enabled
from app.security import coupon_access
from app.security.order_access import authorized_order
from app.services import coupons as coupon_rules
from app.services.mailer import send_order_confirmation
from app.services.receipt import build_receipt

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/orders", tags=["orders"])

#: What a new order may be paid with. Checkout offers exactly these two.
#: NayaPay is no longer offered; orders already placed with it keep their
#: method and the admin can still settle them.
PAYMENT_METHODS = {"cod", "safepay"}

#: A NayaPay transaction ID is a run of letters, digits and dashes. The floor
#: rejects "123" and "paid"; nothing here can prove a transfer happened, only
#: the admin comparing it with the account can.
_REFERENCE = re.compile(r"^[A-Za-z0-9_-]{6,40}$")


class OrderItemIn(BaseModel):
    product_id: int
    #: 0, negatives and absurd amounts are refused (they used to be silently
    #: turned into 1). Stock is the real ceiling, checked below under lock.
    quantity: int = Field(default=1, ge=1, le=100)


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
    # UC-12: only the CODE. Any discount or total the client might send is not
    # a field here and is ignored; the server works both out itself.
    discount_code:  str | None = Field(default=None, max_length=64)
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
    # UC-12: the coupon applied (null when none) and the rupees it took off.
    # total_amount is already the payable amount after the discount.
    discount_code:   str | None = None
    discount_amount: float | None = None
    # Whether the confirmation email actually went out. The order stands
    # either way, so the frontend tells the customer which happened rather
    # than promising an email that may never arrive.
    email_sent:      bool = False

    model_config = {"from_attributes": True}


class PaymentInfoOut(BaseModel):
    nayapay: dict | None = None
    # True when Safepay is configured. Nothing else about it is sent:
    # the keys stay on the server.
    safepay: bool = False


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
    return PaymentInfoOut(nayapay=nayapay, safepay=safepay_enabled())


@router.post("", response_model=OrderOut, summary="Place a new order")
def create_order(payload: OrderCreate, request: Request, db: Session = Depends(get_db)):
    if not payload.items:
        raise HTTPException(status_code=400, detail="Order must contain at least one item.")

    if payload.payment_method == "safepay" and not safepay_enabled():
        raise HTTPException(status_code=400, detail="Safepay is not available right now.")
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
    decrements: list[tuple] = []
    subtotal = Decimal("0.00")
    # Rows are locked for the duration of the transaction so two people
    # checking out the last unit cannot both succeed: the second waits, then
    # re-reads the decremented value and is refused.
    wanted: dict[int, int] = {}
    for entry in payload.items:
        wanted[entry.product_id] = wanted.get(entry.product_id, 0) + max(1, entry.quantity)

    # Lock every product first, in ONE fixed order (by id). Two orders that
    # contain the same products in a different order would otherwise each hold
    # one lock and wait for the other, and PostgreSQL would abort one of them
    # as a deadlock. The checks below still run in the shopper's order.
    locked_products = {}
    for product_id in sorted(wanted):
        product = (
            db.query(Product)
            .filter(Product.id == product_id)
            .with_for_update()
            .first()
        )
        if product is None:
            raise HTTPException(status_code=404, detail=f"Product {product_id} not found.")
        locked_products[product_id] = product

    for product_id, qty in wanted.items():
        product = locked_products[product_id]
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
        # The order is what consumes stock; the decrement is applied below (after
        # the coupon check, so a rejected code changes nothing) and commits in
        # the same transaction as the order row.
        decrements.append((product, on_hand - qty))
        resolved_items.append({
            "product_id": product.id,
            "name": product.name,
            "price": product.price,
            "quantity": qty,
        })
        subtotal += coupon_rules.money(product.price) * qty

    # UC-12. Revalidated here, from the database, whatever the preview said.
    discount_code = discount_amount = None
    total_dec = subtotal
    if payload.discount_code is not None and payload.discount_code.strip():
        coupon_access.check(request)
        code = coupon_rules.normalize_code(payload.discount_code)
        coupon = (db.query(Coupon).filter(Coupon.code == code).first() if code else None)
        applied = coupon_rules.quote(subtotal, coupon)
        if applied is None:
            coupon_access.record_failure(request)
            # The order is not placed with a code that does not work (and the
            # stock locks taken above are released when the request ends).
            raise HTTPException(status_code=400, detail=coupon_rules.INVALID_MESSAGE)
        discount_code, discount_amount, total_dec = applied.code, applied.discount, applied.total
    total = float(total_dec)
    for product, left in decrements:
        product.stock = left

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
        discount_code=discount_code,
        discount_amount=discount_amount,
        status="pending",
    )
    db.add(order)
    db.commit()
    db.refresh(order)

    # Order id, method and amount are enough to trace an order; the
    # customer's name and phone stay in the database, not in log files.
    logger.info("Order #%s placed via %s — %d item(s), Rs.%.0f",
                order.id, order.payment_method, len(resolved_items), order.total_amount)

    # After the commit, never before: the order is the record, and a mail
    # server that is down or misconfigured must not be able to undo it.
    email_sent = send_order_confirmation(order)

    result = OrderOut.model_validate(order)
    result.email_sent = email_sent
    return result


#: Failed order lookups allowed per client within TRACK_WINDOW_S before further
#: lookups are refused (HTTP 429). Only failures count, so a customer who
#: types their details correctly is never locked out. In memory, like the
#: review and admin-login limiters: it resets when the server restarts.
TRACK_MAX_FAILURES = 10
TRACK_WINDOW_S = 15 * 60
_track_failures: dict[str, list[float]] = {}

#: One answer for every kind of mismatch (no such order, wrong phone), so the
#: reply never tells a stranger which order numbers or phones exist.
TRACK_NOT_FOUND = "No order matches that order number and phone number."


def _track_failures_now(client: str, now: float) -> list[float]:
    times = [t for t in _track_failures.get(client, []) if now - t < TRACK_WINDOW_S]
    if times:
        _track_failures[client] = times
    else:
        _track_failures.pop(client, None)
    return times


class TrackedItemOut(BaseModel):
    name:     str
    price:    float
    quantity: int


class TrackedOrderOut(BaseModel):
    """What public order tracking returns: the order's progress, nothing more.

    Deliberately not OrderOut: no e-mail, phone, name, delivery address or
    payment reference (Safepay's tracker token). Whoever holds an order number
    and its phone gets the status of that one order, not the customer's file.
    """
    id:             int
    status:         str
    payment_method: str
    payment_status: str
    items:          list[TrackedItemOut]
    total_amount:   float
    created_at:     datetime | None = None


@router.get("/track", response_model=TrackedOrderOut, summary="Track one order by order number and phone")
def track_order(
    request: Request,
    order_id: int = Query(..., ge=1, le=2_147_483_647),
    phone: str = Query(..., max_length=40),
    db: Session = Depends(get_db),
):
    client = request.client.host if request.client else "unknown"
    now = time.time()
    failures = _track_failures_now(client, now)
    if len(failures) >= TRACK_MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait a few minutes and try again.")

    digits = re.sub(r"\D", "", phone)
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Enter a valid phone number.")

    order = db.query(Order).filter(Order.id == order_id).first()
    # Constant-time compare, and the same answer whether the order is missing
    # or the phone is wrong.
    if order is None or not hmac.compare_digest(str(order.customer_phone), digits):
        _track_failures[client] = failures + [now]
        raise HTTPException(status_code=404, detail=TRACK_NOT_FOUND)

    # A Safepay payment made but never returned from is settled here too.
    reconcile_safepay(db, [order])
    return TrackedOrderOut(
        id=order.id,
        status=order.status,
        payment_method=order.payment_method,
        payment_status=order.payment_status,
        items=[
            TrackedItemOut(name=str(i.get("name", "")), price=float(i.get("price", 0)),
                           quantity=int(i.get("quantity", 1)))
            for i in (order.items or [])
        ],
        total_amount=order.total_amount,
        created_at=order.created_at,
    )


class ReceiptAccessIn(BaseModel):
    phone: str = Field(..., max_length=40)


@router.post("/{order_id}/receipt", summary="The receipt of one order (order number + phone)")
def get_receipt(order_id: int, payload: ReceiptAccessIn, request: Request, db: Session = Depends(get_db)):
    """Built from the stored order only (see services/receipt.py).

    POST so the phone is in the body, not a URL or a log. Same proof of
    ownership, one uniform 404 and failed-attempt limit as the Safepay routes
    and tracking. A Safepay payment made but not yet returned from is settled
    first, so the receipt never shows a stale "awaiting".
    """
    if not 1 <= order_id <= 2_147_483_647:
        raise HTTPException(status_code=404, detail=TRACK_NOT_FOUND)
    order = authorized_order(db, request, order_id, payload.phone)
    reconcile_safepay(db, [order])
    return build_receipt(order)
