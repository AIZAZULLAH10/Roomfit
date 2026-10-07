"""
Payment gateway routes — JazzCash HTTP POST (page redirect).

GET  /api/payment/jazzcash/{order_id}  → page that posts a signed form to JazzCash
POST /api/payment/callback             → JazzCash returns the customer here

The order is placed first (POST /api/orders, payment_method "jazzcash"), so
stock is held and the amount is fixed by the database before any money
moves. Paying is then a matter of settling that order: the amount sent to
JazzCash is read from the order row, never from the browser.
"""

from __future__ import annotations

import html
import logging
from urllib.parse import urlencode

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models import Order
from app.db.session import get_db
from app.services import jazzcash
from app.services.mailer import send_payment_update

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/payment", tags=["payment"])


def jazzcash_enabled() -> bool:
    s = get_settings()
    return all(v.strip() for v in (
        s.JAZZCASH_MERCHANT_ID, s.JAZZCASH_PASSWORD, s.JAZZCASH_INTEGRITY_SALT))


def _charge_rupees(order: Order) -> float:
    """What JazzCash is asked to collect: the order total, unless a sandbox
    test amount is configured."""
    test = get_settings().JAZZCASH_TEST_AMOUNT
    return test if test > 0 else order.total_amount


def _result_url(status: str, order_id: int | None, message: str = "") -> str:
    query = {"status": status}
    if order_id is not None:
        query["order"] = order_id
    if message:
        query["message"] = message[:200]
    return f"{get_settings().FRONTEND_URL.rstrip('/')}/pages/payment-result.html?{urlencode(query)}"


@router.get("/jazzcash/{order_id}", response_class=HTMLResponse,
            summary="Start a JazzCash payment for an order")
def start_jazzcash(order_id: int, db: Session = Depends(get_db)):
    if not jazzcash_enabled():
        raise HTTPException(status_code=503, detail="JazzCash is not configured.")
    order = db.query(Order).filter(Order.id == order_id).first()
    if order is None:
        raise HTTPException(status_code=404, detail=f"Order #{order_id} not found.")
    if order.payment_method != "jazzcash":
        raise HTTPException(status_code=400, detail="This order is not paid by JazzCash.")
    if order.payment_status == "paid":
        return RedirectResponse(_result_url("success", order.id), status_code=303)
    if order.status != "pending":
        raise HTTPException(status_code=409,
                            detail=f"Order #{order.id} is '{order.status}' and can no longer be paid.")

    s = get_settings()
    # A fresh reference for every attempt: JazzCash refuses a reference it
    # has already seen, so a retry after a failed payment needs a new one.
    # Storing it is what lets the callback tie the result to this attempt.
    txn_ref = jazzcash.new_txn_ref()
    order.payment_reference = txn_ref
    order.payment_status = "awaiting"
    db.commit()

    fields = jazzcash.build_request(
        merchant_id=s.JAZZCASH_MERCHANT_ID.strip(),
        password=s.JAZZCASH_PASSWORD.strip(),
        salt=s.JAZZCASH_INTEGRITY_SALT.strip(),
        return_url=s.JAZZCASH_RETURN_URL.strip(),
        order_id=order.id,
        amount_rupees=_charge_rupees(order),
        txn_ref=txn_ref,
        description=f"SmartRoomMatch order {order.id}",
        txn_type=s.JAZZCASH_TXN_TYPE.strip(),
    )
    logger.info("JazzCash: order #%s -> txn %s, charging Rs.%.2f (order total Rs.%.0f)",
                order.id, txn_ref, _charge_rupees(order), order.total_amount)

    inputs = "\n".join(
        f'<input type="hidden" name="{html.escape(k)}" value="{html.escape(v)}">'
        for k, v in fields.items())
    page = f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><title>Redirecting to JazzCash…</title>
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>body{{font-family:system-ui,sans-serif;display:grid;place-items:center;min-height:90vh;
background:#1c1714;color:#f3ece4;text-align:center}}button{{padding:.6rem 1.2rem;border-radius:8px;
border:0;background:#c8a26b;color:#1c1714;font-weight:700;cursor:pointer}}</style></head>
<body><form id="jc" method="post" action="{html.escape(s.JAZZCASH_POST_URL)}">
{inputs}
<p>Taking you to JazzCash to pay for order #{order.id}…</p>
<noscript><button type="submit">Continue to JazzCash</button></noscript>
</form><script>document.getElementById("jc").submit();</script></body></html>"""
    return HTMLResponse(page, headers={"Cache-Control": "no-store"})


@router.post("/callback", summary="JazzCash return URL")
async def jazzcash_callback(request: Request, db: Session = Depends(get_db)):
    form = {k: str(v) for k, v in (await request.form()).items()}
    order_id = jazzcash.order_id_from_bill_reference(form.get("pp_BillReference", ""))
    code = form.get("pp_ResponseCode", "")
    message = form.get("pp_ResponseMessage", "")

    # Nothing in an unsigned (or wrongly signed) result is trusted, not even
    # the order it names: anyone can POST to this URL.
    salt = get_settings().JAZZCASH_INTEGRITY_SALT.strip()
    if not jazzcash.verify(form, salt):
        logger.warning("JazzCash callback with a bad signature (order ref %r, code %r, %r).",
                       form.get("pp_BillReference"), code, message)
        # Enough to work out how the response was signed. The response
        # carries no password; the hash alone is useless without the salt.
        logger.warning("JazzCash callback fields: %s",
                       {k: ("***" if k == "pp_Password" else v) for k, v in form.items()})
        logger.warning("JazzCash signing variant that matches: %s",
                       jazzcash.diagnose(form, salt) or "none")
        return RedirectResponse(
            _result_url("failed", None, "The payment response could not be verified."),
            status_code=303)

    order = db.query(Order).filter(Order.id == order_id).first() if order_id else None
    if order is None or order.payment_method != "jazzcash":
        logger.warning("JazzCash callback for unknown order ref %r.", form.get("pp_BillReference"))
        return RedirectResponse(_result_url("failed", None, "Order not found."), status_code=303)

    # Only the latest attempt counts: an older reference (a tab left open
    # from a failed try) must not overwrite the result of a newer one.
    if form.get("pp_TxnRefNo") != order.payment_reference:
        logger.warning("JazzCash callback for stale txn %s on order #%s (current %s).",
                       form.get("pp_TxnRefNo"), order.id, order.payment_reference)
        return RedirectResponse(_result_url(
            "success" if order.payment_status == "paid" else "failed", order.id,
            "" if order.payment_status == "paid" else "That payment attempt has expired."),
            status_code=303)

    if form.get("pp_Amount") != jazzcash.to_paisa(_charge_rupees(order)):
        logger.error("JazzCash amount mismatch on order #%s: got %s, expected %s.",
                     order.id, form.get("pp_Amount"), jazzcash.to_paisa(_charge_rupees(order)))
        return RedirectResponse(_result_url("failed", order.id, "Payment amount did not match."),
                                status_code=303)

    if code == jazzcash.SUCCESS_CODE:
        newly_paid = order.payment_status != "paid"
        order.payment_status = "paid"
        db.commit()
        logger.info("JazzCash: order #%s paid (txn %s).", order.id, order.payment_reference)
        if newly_paid:
            send_payment_update(order)
        return RedirectResponse(_result_url("success", order.id), status_code=303)

    if code in jazzcash.PENDING_CODES:
        logger.info("JazzCash: order #%s pending (%s %s).", order.id, code, message)
        return RedirectResponse(_result_url("pending", order.id, message), status_code=303)

    # Failed or cancelled. The order stays pending with its stock held, so
    # the customer can try again from the result page; the admin can cancel
    # it (which restores stock) if they never do.
    if order.payment_status != "paid":
        order.payment_status = "rejected"
        db.commit()
    logger.info("JazzCash: order #%s failed (%s %s).", order.id, code, message)
    # The full (signed, secret-free) response: JazzCash's message is generic,
    # and the other fields are what its support asks for.
    logger.info("JazzCash failure fields: %s",
                {k: v for k, v in form.items() if k not in ("pp_SecureHash", "pp_Password")})
    return RedirectResponse(_result_url("failed", order.id, message or f"Code {code}"),
                            status_code=303)
