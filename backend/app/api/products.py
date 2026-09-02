"""
Store routes — backed by PostgreSQL.

GET /api/products             → list all (optional ?category= filter)
GET /api/products/categories  → list distinct categories
GET /api/products/{id}        → single product
"""

import logging

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel
from sqlalchemy.orm import Session

from app.db.models import Product
from app.db.session import get_db

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/products", tags=["store"])


class ProductOut(BaseModel):
    id: int
    name: str
    category: str
    subcategory: str
    price: float
    tags: list[str]
    image_url: str

    model_config = {"from_attributes": True}


@router.get("/categories", response_model=list[str], summary="List all product categories")
def list_categories(db: Session = Depends(get_db)):
    rows = db.query(Product.category).distinct().order_by(Product.category).all()
    return [r[0] for r in rows]


@router.get("", response_model=list[ProductOut], summary="List all products")
def list_products(
    category: str | None = Query(default=None, description="Filter by category"),
    db: Session = Depends(get_db),
):
    q = db.query(Product)
    if category:
        q = q.filter(Product.category == category)
    return q.order_by(Product.id).all()


@router.get("/{product_id}", response_model=ProductOut, summary="Get a single product by ID")
def get_product(product_id: int, db: Session = Depends(get_db)):
    product = db.query(Product).filter(Product.id == product_id).first()
    if product is None:
        raise HTTPException(status_code=404, detail=f"Product '{product_id}' not found.")
    return product
