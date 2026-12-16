"""
Automatic expiry of unpaid Safepay orders (finding S-4).

An unpaid Safepay order holds its stock for ORDER_EXPIRY_MINUTES (30) from the
moment it was placed. After that it is marked ``expired`` and the stock goes
back on sale. COD orders are never touched.

How it runs, and why it does not rely on a timer alone
------------------------------------------------------
* A sweep every ORDER_EXPIRY_SWEEP_S seconds, started with the application
  (``sweep_forever``), including once at startup, so a restart catches up on
  anything that came due while the server was down.
* The same rule is applied whenever an order is touched: starting a payment,
  the payment status, order tracking and the admin list all go through
  ``payments.reconcile`` / ``payments.expire_order``.
* ``scripts/expire_unpaid_orders.py`` runs one sweep, for a cron job or Task
  Scheduler when the in-process sweep is turned off (ORDER_EXPIRY_SWEEP_S=0).

Several workers may all sweep. That is safe: every decision is made under the
order's row lock and re-checked there, so one order is expired, and its stock
released, exactly once, and a worker that loses the race finds nothing to do.
The in-memory timer is only a convenience; correctness never depends on it.

The work that matters (verifying with Safepay, locking, releasing stock) lives
in ``api.payments.expire_order``.
"""

from __future__ import annotations

import asyncio
import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app.api import payments
from app.config import get_settings
from app.db.models import Order

logger = logging.getLogger(__name__)

#: Orders handled per sweep, so one sweep stays short; the next picks up the rest.
SWEEP_BATCH = 50


def expire_due_orders(db: Session, *, now: datetime | None = None, limit: int = SWEEP_BATCH) -> dict[str, int]:
    """Expire every unpaid Safepay order past its limit. Idempotent.

    Returns how many orders ended each way: ``expired``, ``paid`` (Safepay
    showed they had been paid), ``unchecked`` (Safepay could not be asked; the
    next sweep tries again) and ``not_due``.
    """
    now = now or datetime.now(timezone.utc)
    minutes = get_settings().ORDER_EXPIRY_MINUTES
    cutoff = now - timedelta(minutes=minutes)
    ids = [row[0] for row in (
        db.query(Order.id)
        .filter(Order.payment_method == "safepay", Order.status == "pending",
                Order.payment_status.in_(payments.UNPAID_STATUSES), Order.created_at <= cutoff)
        .order_by(Order.created_at)
        .limit(limit)
        .all())]
    db.commit()
    counts = {"expired": 0, "paid": 0, "unchecked": 0, "not_due": 0}
    for order_id in ids:
        try:
            counts[payments.expire_order(db, order_id, now=now)] += 1
        except Exception as exc:                            # one bad order must not stop the rest
            db.rollback()
            logger.warning("Order #%s: expiry failed (%s).", order_id, exc)
    return counts


def sweep_once() -> dict[str, int]:
    """One sweep in its own database session."""
    from app.db.session import SessionLocal
    db = SessionLocal()
    try:
        counts = expire_due_orders(db)
        if counts["expired"] or counts["paid"]:
            logger.info("Order expiry sweep: %s", counts)
        return counts
    finally:
        db.close()


async def sweep_forever(interval_s: int) -> None:
    """Sweep now and then every ``interval_s`` seconds, until cancelled.

    The work is blocking (database, Safepay over HTTP), so it runs in a
    thread; a failed sweep is logged and the loop carries on.
    """
    while True:
        try:
            await asyncio.to_thread(sweep_once)
        except asyncio.CancelledError:
            raise
        except Exception as exc:
            logger.warning("Order expiry sweep failed: %s", exc)
        await asyncio.sleep(max(5, int(interval_s)))
