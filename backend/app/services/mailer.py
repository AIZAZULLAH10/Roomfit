"""
Order confirmation email.

Sending is best-effort and deliberately cannot fail an order. The order is
already committed by the time this runs: the customer has placed it, the
money side is agreed, and the row is the record. A dead SMTP host or a
typo'd password must not turn that into a 500 and a lost sale — it produces
a warning in the log and `sent=False` in the response instead.

Unconfigured is a normal state, not an error. With no SMTP host set the
project runs exactly as before and simply reports that no email went out,
so the checkout flow can be demonstrated without a mail account.
"""

from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from email.utils import formataddr

from app.config import get_settings

logger = logging.getLogger(__name__)

#: Never hold a request open longer than this waiting on a mail server.
_TIMEOUT_S = 10


def is_configured() -> bool:
    s = get_settings()
    return bool(s.MAIL_ENABLED and s.SMTP_HOST and s.MAIL_FROM)


def _money(amount: float) -> str:
    return f"Rs. {amount:,.0f}"


def _build_message(order) -> EmailMessage:
    settings = get_settings()
    msg = EmailMessage()
    msg["Subject"] = f"Order #{order.id} received — SmartRoomMatch"
    msg["From"] = formataddr((settings.MAIL_FROM_NAME, settings.MAIL_FROM))
    msg["To"] = formataddr((order.customer_name, order.customer_email))

    lines = [f"  - {i['name']} x{i.get('quantity', 1)}  {_money(i['price'] * i.get('quantity', 1))}"
             for i in (order.items or [])]
    payment = {"cod": "Cash on Delivery", "nayapay": "NayaPay", "jazzcash": "JazzCash",
               "easypaisa": "EasyPaisa"}.get(order.payment_method, order.payment_method)
    pay_note = ""
    if order.payment_method == "nayapay":
        pay_note = (
            f"We will confirm your order as soon as we have matched your NayaPay\n"
            f"payment (transaction ID {order.payment_reference}) to our account.\n\n"
        )
    elif order.payment_method == "jazzcash":
        pay_note = (
            "Complete the payment on the JazzCash page you were taken to. We\n"
            "will email you as soon as JazzCash confirms it.\n\n"
        )

    msg.set_content(
        f"Hi {order.customer_name},\n\n"
        f"Thanks for your order. We have it, and we will email you again\n"
        f"as soon as it is confirmed.\n\n"
        f"Order number: #{order.id}\n"
        f"Total: {_money(order.total_amount)}\n"
        f"Payment: {payment}\n"
        f"Delivering to:\n{order.shipping_address}\n\n"
        f"Items\n" + "\n".join(lines) + "\n\n"
        f"{pay_note}"
        f"You can check on it any time using your phone number, {order.customer_phone},\n"
        f"on the Track Order page.\n\n"
        f"— SmartRoomMatch\n"
    )

    # An HTML alternative for clients that prefer it; the plain text above
    # stays the source of truth for anything that does not render HTML.
    rows = "".join(
        f"<tr><td style='padding:6px 0'>{i['name']} &times;{i.get('quantity', 1)}</td>"
        f"<td style='padding:6px 0;text-align:right'>{_money(i['price'] * i.get('quantity', 1))}</td></tr>"
        for i in (order.items or [])
    )
    msg.add_alternative(
        f"""<html><body style="font-family:system-ui,sans-serif;color:#241D17">
        <h2 style="color:#A67C3D;margin:0 0 .3rem">Order #{order.id} received</h2>
        <p>Hi {order.customer_name}, thanks for your order — we will email you again once it is confirmed.</p>
        <table style="width:100%;max-width:480px;border-collapse:collapse">{rows}
          <tr><td style="padding:10px 0;border-top:1px solid #E4DCD0"><strong>Total</strong></td>
              <td style="padding:10px 0;border-top:1px solid #E4DCD0;text-align:right">
              <strong>{_money(order.total_amount)}</strong></td></tr>
        </table>
        <p><strong>Payment:</strong> {payment}{(" &mdash; awaiting verification of transaction " + str(order.payment_reference)) if order.payment_method == "nayapay" else ""}<br>
           <strong>Delivering to:</strong><br>{(order.shipping_address or '').replace(chr(10), '<br>')}</p>
        <p style="color:#5C5147;font-size:14px">Track it any time with your phone number,
           {order.customer_phone}, on the Track Order page.</p>
        </body></html>""",
        subtype="html",
    )
    return msg


def _deliver(message: EmailMessage) -> None:
    """Connect, secure, authenticate, send. Raises on any failure."""
    settings = get_settings()
    if settings.SMTP_USE_SSL:
        server = smtplib.SMTP_SSL(settings.SMTP_HOST, settings.SMTP_PORT,
                                  timeout=_TIMEOUT_S, context=ssl.create_default_context())
    else:
        server = smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=_TIMEOUT_S)
    with server:
        if settings.SMTP_USE_TLS and not settings.SMTP_USE_SSL:
            server.starttls(context=ssl.create_default_context())
        if settings.SMTP_USER:
            server.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
        server.send_message(message)


def send_order_confirmation(order) -> bool:
    """Email the customer their confirmation. Returns whether it went out."""
    if not is_configured():
        logger.info("Order #%s: email not configured — skipping confirmation.", order.id)
        return False

    try:
        _deliver(_build_message(order))
        logger.info("Order #%s: confirmation emailed to %s", order.id, order.customer_email)
        return True
    except Exception as exc:
        # Deliberately broad: every failure mode here (DNS, auth, TLS, timeout,
        # a rejected recipient) has the same correct handling — the order
        # stands and the customer is told the email did not go out.
        logger.warning("Order #%s: confirmation email failed (non-fatal): %s", order.id, exc)
        return False


#: What each status means to the customer, in their words rather than ours.
_STATUS_COPY = {
    "confirmed": ("confirmed",
                  "Your order is confirmed and is being prepared for dispatch."),
    "shipped":   ("on its way",
                  "Your order has left us and is on its way to you."),
    "delivered": ("delivered",
                  "Your order has been delivered. We hope it fits beautifully."),
    "cancelled": ("cancelled",
                  "Your order has been cancelled. If this is unexpected, reply to this email."),
}


def send_status_update(order) -> bool:
    """Tell the customer their order moved. Best-effort, like the confirmation.

    Separate from the placement email because they say different things: one
    acknowledges an order was received, this one reports what has happened to
    it since. A status with nothing worth saying is simply not sent.
    """
    copy = _STATUS_COPY.get(order.status)
    if copy is None:
        return False
    if not is_configured():
        logger.info("Order #%s -> %s: email not configured, no notice sent.",
                    order.id, order.status)
        return False

    headline, body = copy
    settings = get_settings()
    try:
        msg = EmailMessage()
        msg["Subject"] = f"Order #{order.id} {headline} — SmartRoomMatch"
        msg["From"] = formataddr((settings.MAIL_FROM_NAME, settings.MAIL_FROM))
        msg["To"] = formataddr((order.customer_name, order.customer_email))
        msg.set_content(
            f"Hi {order.customer_name},\n\n"
            f"{body}\n\n"
            f"Order number: #{order.id}\n"
            f"Total: {_money(order.total_amount)}\n\n"
            f"Track it any time with your phone number, {order.customer_phone}.\n\n"
            f"— SmartRoomMatch\n"
        )
        msg.add_alternative(
            f"""<html><body style="font-family:system-ui,sans-serif;color:#241D17">
            <h2 style="color:#A67C3D;margin:0 0 .3rem">Order #{order.id} {headline}</h2>
            <p>Hi {order.customer_name}, {body}</p>
            <p><strong>Total:</strong> {_money(order.total_amount)}</p>
            <p style="color:#5C5147;font-size:14px">Track it any time with your phone
               number, {order.customer_phone}.</p>
            </body></html>""",
            subtype="html",
        )
        _deliver(msg)
        logger.info("Order #%s -> %s: notice emailed to %s",
                    order.id, order.status, order.customer_email)
        return True
    except Exception as exc:
        logger.warning("Order #%s -> %s: status email failed (non-fatal): %s",
                       order.id, order.status, exc)
        return False


def send_payment_update(order) -> bool:
    """Tell a NayaPay customer whether their payment was matched, or a
    JazzCash customer that their payment went through.

    Best-effort like every other email here: the payment decision is already
    saved, and a mail server that is down must not be able to undo it.
    """
    if order.payment_method == "jazzcash":
        # A failed JazzCash payment is shown on screen with a retry button;
        # an email about it would only arrive after the customer has moved on.
        if order.payment_status != "paid":
            return False
    elif order.payment_method != "nayapay" or order.payment_status not in ("paid", "rejected"):
        return False
    if not is_configured():
        logger.info("Order #%s payment %s: email not configured, no notice sent.",
                    order.id, order.payment_status)
        return False

    if order.payment_method == "jazzcash":
        headline = "payment received"
        body = (f"JazzCash has confirmed your payment (transaction "
                f"{order.payment_reference}). Your order is next in line to be "
                f"confirmed, and we will email you when it is.")
    elif order.payment_status == "paid":
        headline = "payment received"
        body = ("We have matched your NayaPay payment. Your order is next in line "
                "to be confirmed, and we will email you when it is.")
    else:
        headline = "payment could not be verified"
        body = (f"We could not find a NayaPay payment matching transaction ID "
                f"{order.payment_reference}. Please reply to this email with the "
                f"correct transaction ID or a screenshot of your receipt.")

    settings = get_settings()
    try:
        msg = EmailMessage()
        msg["Subject"] = f"Order #{order.id}: {headline} — SmartRoomMatch"
        msg["From"] = formataddr((settings.MAIL_FROM_NAME, settings.MAIL_FROM))
        msg["To"] = formataddr((order.customer_name, order.customer_email))
        msg.set_content(
            f"Hi {order.customer_name},\n\n{body}\n\n"
            f"Order number: #{order.id}\nTotal: {_money(order.total_amount)}\n\n"
            f"— SmartRoomMatch\n"
        )
        _deliver(msg)
        logger.info("Order #%s: payment notice (%s) emailed to %s",
                    order.id, order.payment_status, order.customer_email)
        return True
    except Exception as exc:
        logger.warning("Order #%s: payment email failed (non-fatal): %s", order.id, exc)
        return False
