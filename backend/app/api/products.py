"""
Store routes — 30% milestone.

GET /api/products          → list all (optional ?category= filter)
GET /api/products/{id}     → single product

No MongoDB — reads from static catalog. Endpoints are thin: parse
query params, call catalog functions, return JSON. No business logic here.
"""

import logging

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel

from app.data.catalog import (
    CATEGORIES,
    get_all_products,
    get_product_by_id,
    get_products_by_category,
)

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/products", tags=["store"])


class ProductOut(BaseModel):
    id: str
    name: str
    category: str
    price: float
    tags: list[str]
    image_url: str


def _to_out(p) -> ProductOut:
    return ProductOut(
        id=p.id,
        name=p.name,
        category=p.category,
        price=p.price,
        tags=list(p.tags),
        image_url=p.image_url,
    )


@router.get("/categories", response_model=list[str], summary="List all product categories")
def list_categories():
    return CATEGORIES


@router.get("", response_model=list[ProductOut], summary="List all products")
def list_products(category: str | None = Query(default=None, description="Filter by category")):
    products = get_products_by_category(category) if category else get_all_products()
    return [_to_out(p) for p in products]


@router.get("/{product_id}", response_model=ProductOut, summary="Get a single product by ID")
def get_product(product_id: str):
    product = get_product_by_id(product_id)
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return _to_out(product)
