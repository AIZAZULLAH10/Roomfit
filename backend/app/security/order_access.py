"""Proof of ownership for a guest order: its number AND the phone it was placed with."""

from __future__ import annotations

import hmac
import re
import time

from fastapi import HTTPException, Request
from sqlalchemy.orm import Session

from app.db.models import Order

MAX_FAILURES = 10
WINDOW_S = 15 * 60
_failures: dict[str, list[float]] = {}

#: The only message for "no such order" and "wrong phone".
NOT_FOUND = "No order matches that order number and phone number."


def _client(request: Request) -> str:
    return request.client.host if request.client else "unknown"


def _recent(client: str, now: float) -> list[float]:
    times = [t for t in _failures.get(client, []) if now - t < WINDOW_S]
    if times:
        _failures[client] = times
    else:
        _failures.pop(client, None)
    return times


def reset() -> None:
    """Forget every recorded failure (tests)."""
    _failures.clear()


def authorized_order(db: Session, request: Request, order_id: int, phone: str) -> Order:
    """The order, if ``phone`` is the one it was placed with; otherwise raise."""
    client = _client(request)
    now = time.time()
    failures = _recent(client, now)
    if len(failures) >= MAX_FAILURES:
        raise HTTPException(status_code=429, detail="Too many attempts. Please wait a few minutes and try again.")

    digits = re.sub(r"\D", "", phone or "")
    if len(digits) < 10:
        raise HTTPException(status_code=400, detail="Enter a valid phone number.")

    order = db.query(Order).filter(Order.id == order_id).first()
    stored = str(order.customer_phone) if order is not None else ""
    # Compared even when there is no order, so both failures take the same path.
    if not hmac.compare_digest(stored, digits) or order is None:
        _failures[client] = failures + [now]
        raise HTTPException(status_code=404, detail=NOT_FOUND)
    return order
