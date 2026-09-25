"""
Interaction logging — the data behind the admin dashboard's charts.

POST /api/events  → record one interaction (public, fire-and-forget)

Public because the browser is the only thing that knows a card was clicked
or a search was typed. That makes the numbers indicative rather than
authoritative: anyone can post to this endpoint, so the charts describe
behaviour, they do not audit it. Nothing here is used for pricing,
recommendations or access control, so that is an acceptable trade.

Three things keep it from becoming a liability:
  - the payload shape is fixed and validated, so it cannot be used as a
    free-text store,
  - referrers are reduced to a bare host, so no other site's paths or query
    strings are ever written down,
  - a failure to record is swallowed. A dropped analytics row must never
    break the page the shopper is on.
"""

import logging
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, field_validator
from sqlalchemy.orm import Session

from app.db.models import Event
from app.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/events", tags=["analytics"])

KINDS = {"view", "click", "search", "visit"}

#: Long queries are pastes, not searches, and bloat the grouping.
_MAX_QUERY = 120
_MAX_PATH = 200


class EventIn(BaseModel):
    kind: str
    product_id: int | None = None
    query: str | None = None
    referrer: str | None = None
    path: str | None = None

    @field_validator("kind")
    @classmethod
    def _known_kind(cls, v: str) -> str:
        v = v.strip().lower()
        if v not in KINDS:
            raise ValueError(f"kind must be one of {sorted(KINDS)}")
        return v


def _host_of(referrer: str | None) -> str | None:
    """Reduce a referrer to its host, or None for same-site and direct.

    Storing the full URL would mean keeping other sites' paths and query
    strings, which is more than is needed to answer "where do visitors come
    from" and more than should be kept.
    """
    if not referrer:
        return None
    try:
        host = urlparse(referrer).netloc.lower()
    except Exception:
        return None
    if not host:
        return None
    # Our own pages are not a traffic source.
    if host.startswith(("127.0.0.1", "localhost")):
        return None
    return host[:120].removeprefix("www.")


@router.post("", status_code=204, summary="Record one interaction")
def record(payload: EventIn, request: Request, db: Session = Depends(get_db)):
    try:
        event = Event(
            kind=payload.kind,
            product_id=payload.product_id,
            query=(payload.query or "").strip()[:_MAX_QUERY].lower() or None,
            # Prefer what the page reported; fall back to the browser's own
            # header, which is absent on direct visits.
            referrer=_host_of(payload.referrer or request.headers.get("referer")),
            path=(payload.path or "")[:_MAX_PATH] or None,
        )
        db.add(event)
        db.commit()
    except Exception as exc:
        db.rollback()
        # Never surfaced: the shopper's page must not care that a chart lost
        # a row. 204 either way.
        logger.warning("Event not recorded (non-fatal): %s", exc)
    return None
