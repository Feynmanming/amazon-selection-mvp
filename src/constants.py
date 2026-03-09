from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List


@dataclass(frozen=True)
class Thresholds:
    min_monthly_sales: int = 300
    min_sales_growth: float = 10.0
    max_rating: float = 4.0
    min_price: float = 30.0
    max_review_count: int = 100
    min_gross_margin: float = 40.0
    min_category_revenue: float = 5_000_000.0

    # S3 defaults (percent of selling price)
    return_reserve_pct: float = 5.0
    seeding_pct: float = 5.0
    ad_pct: float = 5.0
    fx_loss_pct: float = 2.0
    platform_fee_pct: float = 15.0

    # Investment assumptions
    default_order_qty: int = 500
    roi_pass_pct: float = 15.0


CANONICAL_COLUMN_MAP: Dict[str, List[str]] = {
    "asin": ["ASIN", "asin"],
    "title": ["标题", "商品标题", "Title", "title"],
    "monthly_sales": ["月销量", "月销量(件)", "Monthly Sales"],
    "sales_growth": ["月销量增长率", "销量增长率", "Monthly Sales Growth"],
    "rating": ["评分", "Rating"],
    "price": ["价格($)", "售价", "Price", "price"],
    "review_count": ["评分数", "评论数", "Reviews", "review_count"],
    "gross_margin": ["毛利率", "Gross Margin", "gross_margin"],
    "shipping_type": ["配送方式", "物流方式", "Shipping Type"],
    "buybox_type": ["BuyBox类型", "卖家类型", "BuyBox Type"],
    "days_on_market": ["上架天数", "Days on Market"],
    "category_path": ["类目路径", "类目", "Category Path"],
    "category": ["小类目", "类目节点", "Subcategory", "category"],
    "monthly_revenue": ["月销售额($)", "月销售额", "Monthly Revenue"],
    "brand": ["品牌", "Brand"],
    "fba_fee": ["FBA($)", "FBA费用", "FBA Fee"],
    "weight": ["包装重量", "重量", "Weight"],
    "size_tier": ["包装尺寸分段", "尺寸分段", "Size Tier"],
    "tdc_cost": ["商品TDC($)", "TDC", "1688价格", "采购价", "TDC Cost"],
}


FORBIDDEN_CATEGORY_KEYWORDS = [
    "母婴",
    "农药",
    "杀菌",
    "儿童",
    "成人用品",
    "版权",
    "IP",
    "食品",
    "医药",
    "手机",
    "服装",
    "鞋",
    "珠宝",
    "电子",
    "小家电配件",
    "工具",
    "视频游戏",
    "工业五金",
    "时尚配件",
]


CERT_RULES = {
    "儿童": ["CPC", "CPSC"],
    "电子": ["FCC"],
    "电源": ["UL"],
    "充电": ["UL"],
    "食品": ["FDA"],
    "化妆": ["FDA"],
    "抑菌": ["EPA"],
    "杀虫": ["EPA"],
}


COPY_RISK_WORDS = ["cure", "FDA approved", "guaranteed"]
