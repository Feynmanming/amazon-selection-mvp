from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Optional

from src.db.enums import SourceType


@dataclass(frozen=True)
class ScanCandidate:
    asin: str
    title: str
    source_type: SourceType
    source_value: str
    source_rank: int
    category: Optional[str] = None
    category_path: Optional[str] = None
    brand: Optional[str] = None
    price: Optional[Decimal] = None


@dataclass(frozen=True)
class SellerSpriteValidationSnapshot:
    monthly_sales: Optional[int] = None
    sales_growth: Optional[Decimal] = None
    rating: Optional[Decimal] = None
    review_count: Optional[int] = None
    days_on_market: Optional[int] = None
    monthly_revenue: Optional[Decimal] = None
    size_tier: Optional[str] = None
    fba_fee: Optional[Decimal] = None
    category_path: Optional[str] = None
    primary_keyword: Optional[str] = None
    product_concentration_top12: Optional[Decimal] = None
    search_volume: Optional[int] = None
