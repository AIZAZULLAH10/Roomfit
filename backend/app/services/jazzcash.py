"""
JazzCash HTTP POST (page redirect) — building and checking signed requests.

The flow has three legs and only the first and last touch this server:

1. The browser asks the backend to pay an order. The backend builds the
   ``pp_*`` fields, signs them, and returns a page whose form posts itself to
   JazzCash. The merchant password and integrity salt stay here; the browser
   only ever carries the finished signature.
2. The customer pays on JazzCash's own page (wallet, card or voucher).
3. JazzCash sends the customer's browser back to ``pp_ReturnURL`` with a
   signed result. The backend recomputes the signature before believing a
   word of it — anyone can POST to a callback URL.

Signature (``pp_SecureHash``), as JazzCash specifies for version 1.1:
every field whose name starts with ``pp`` (``pp_*`` and ``ppmpf_*``), except
the hash itself and any with an empty value, sorted by name; their values
joined with ``&``; the integrity salt and ``&`` prepended; HMAC-SHA256 of
that string keyed with the salt; uppercase hex.

Everything here is pure: no database, no settings lookups, so the signing
rule can be tested against fixed inputs.
"""

from __future__ import annotations

import hashlib
import hmac
import re
import secrets
from datetime import datetime, timedelta, timezone
from typing import Mapping

#: JazzCash timestamps are Pakistan Standard Time. A fixed offset rather than
#: a tz database name, because Windows Python ships without tzdata and PKT
#: has had no daylight saving since 2009.
PKT = timezone(timedelta(hours=5), "PKT")

#: How long the customer has to finish paying before JazzCash expires the
#: transaction.
EXPIRY = timedelta(days=1)

#: Result codes. Anything else is a failure, with ``pp_ResponseMessage``
#: saying why.
SUCCESS_CODE = "000"
#: Voucher (OTC) transactions: the order is booked and the customer pays at
#: a shop later, so it is neither paid nor failed yet.
PENDING_CODES = frozenset({"124", "157"})

#: JazzCash rejects most punctuation in free-text fields.
_UNSAFE = re.compile(r"[^A-Za-z0-9 ]+")


def secure_hash(fields: Mapping[str, object], salt: str) -> str:
    """The ``pp_SecureHash`` for ``fields`` (request or response)."""
    signed = sorted(
        (k, str(v)) for k, v in fields.items()
        if k.startswith("pp") and k != "pp_SecureHash" and v is not None and str(v) != ""
    )
    message = "&".join([salt] + [v for _, v in signed])
    return hmac.new(salt.encode(), message.encode(), hashlib.sha256).hexdigest().upper()


#: The bank id every request is sent with (see :func:`build_request`).
BANK_ID = "TBANK"


def verify(fields: Mapping[str, object], salt: str) -> bool:
    """True when ``fields`` carry a valid signature from someone holding ``salt``.

    Mobile-wallet responses come back with ``pp_BankID`` empty, yet JazzCash
    signs them with the bank id the request was sent with — measured on a
    real sandbox response, where only that substitution reproduced the hash.
    So a response with an empty bank id is also checked with ours filled in.
    Either way the hash must still be made with the salt, so this widens
    nothing an attacker can use.
    """
    received = str(fields.get("pp_SecureHash") or "").upper()
    if not received or not salt:
        return False
    candidates = [fields]
    if not fields.get("pp_BankID"):
        candidates.append({**fields, "pp_BankID": BANK_ID})
    # Constant time: a byte-by-byte compare would leak how much of a forged
    # hash was right.
    return any(hmac.compare_digest(received, secure_hash(f, salt)) for f in candidates)


def diagnose(fields: Mapping[str, object], salt: str) -> str | None:
    """Which signing variant, if any, produces the hash JazzCash sent.

    Only for the log when :func:`verify` fails, to pin down how a gateway
    response was signed without guessing.
    """
    received = str(fields.get("pp_SecureHash") or "").upper()
    items = [(k, str(v)) for k, v in fields.items() if k != "pp_SecureHash"]

    def mac(values):
        msg = "&".join([salt] + values)
        return hmac.new(salt.encode(), msg.encode(), hashlib.sha256).hexdigest().upper()

    variants = {
        "pp-prefixed, non-empty, sorted": sorted((k, v) for k, v in items if k.startswith("pp") and v),
        "pp-prefixed, including empty, sorted": sorted((k, v) for k, v in items if k.startswith("pp")),
        "pp_ only (no ppmpf), non-empty, sorted": sorted((k, v) for k, v in items if k.startswith("pp_") and v),
        "all fields, non-empty, sorted": sorted((k, v) for k, v in items if v),
        "pp-prefixed, non-empty, case-insensitive sort": sorted(
            ((k, v) for k, v in items if k.startswith("pp") and v), key=lambda kv: kv[0].lower()),
        "pp-prefixed, non-empty, posted order": [(k, v) for k, v in items if k.startswith("pp") and v],
    }
    for name, kv in variants.items():
        if mac([v for _, v in kv]) == received:
            return name
    return None


def new_txn_ref(now: datetime | None = None) -> str:
    """A transaction reference JazzCash has not seen: ``T`` + time + noise.

    The time alone collides when a customer retries within the same second;
    three random digits make that vanishingly unlikely. 18 characters, under
    JazzCash's 20.
    """
    now = (now or datetime.now(PKT)).astimezone(PKT)
    return f"T{now:%Y%m%d%H%M%S}{secrets.randbelow(1000):03d}"


def to_paisa(amount_rupees: float) -> str:
    """JazzCash amounts are whole paisa (1 rupee = 100), as a digit string."""
    return str(int(round(float(amount_rupees) * 100)))


def bill_reference(order_id: int) -> str:
    """The order's id as JazzCash will echo it back (letters and digits only)."""
    return f"ORDER{int(order_id)}"


def order_id_from_bill_reference(ref: str) -> int | None:
    m = re.fullmatch(r"ORDER(\d+)", ref or "")
    return int(m.group(1)) if m else None


def build_request(
    *,
    merchant_id: str,
    password: str,
    salt: str,
    return_url: str,
    order_id: int,
    amount_rupees: float,
    txn_ref: str,
    description: str,
    txn_type: str = "",
    now: datetime | None = None,
) -> dict[str, str]:
    """Every field of the redirect form, signed."""
    now = (now or datetime.now(PKT)).astimezone(PKT)
    fields = {
        "pp_Version": "1.1",
        "pp_TxnType": txn_type,
        "pp_Language": "EN",
        "pp_MerchantID": merchant_id,
        "pp_SubMerchantID": "",
        "pp_Password": password,
        "pp_BankID": BANK_ID,
        "pp_ProductID": "RETL",
        "pp_TxnRefNo": txn_ref,
        "pp_Amount": to_paisa(amount_rupees),
        "pp_TxnCurrency": "PKR",
        "pp_TxnDateTime": f"{now:%Y%m%d%H%M%S}",
        "pp_BillReference": bill_reference(order_id),
        "pp_Description": (_UNSAFE.sub(" ", description).strip() or "Order")[:100],
        "pp_TxnExpiryDateTime": f"{now + EXPIRY:%Y%m%d%H%M%S}",
        "pp_ReturnURL": return_url,
        "ppmpf_1": str(order_id),
        "ppmpf_2": "",
        "ppmpf_3": "",
        "ppmpf_4": "",
        "ppmpf_5": "",
    }
    fields["pp_SecureHash"] = secure_hash(fields, salt)
    return fields
