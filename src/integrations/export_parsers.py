from __future__ import annotations

from pathlib import Path
from typing import Any, Optional

import pandas as pd

from src.db.enums import SourceType
from src.db.seed import normalize_text


COLUMN_ALIASES = {
    "asin": ["asin", "ASIN"],
    "title": ["title", "标题", "产品标题", "产品名称"],
    "category": ["category", "类目", "小类目"],
    "category_path": ["category_path", "类目路径", "分类路径"],
    "brand": ["brand", "品牌"],
    "price": ["price", "售价($)", "售价", "价格", "listing_price"],
    "monthly_sales": ["monthly_sales", "月销量", "estimated_sales"],
    "sales_growth": ["sales_growth", "月销量增长率", "销量增长率", "growth_rate"],
    "rating": ["rating", "评分", "星级"],
    "review_count": ["review_count", "评论数", "评分数", "reviews"],
    "days_on_market": ["days_on_market", "上架天数", "days_listed"],
    "monthly_revenue": ["monthly_revenue", "月销售额($)", "月销售额", "estimated_revenue"],
    "size_tier": ["size_tier", "包装尺寸分段", "尺寸分段", "size_tier_name"],
    "fba_fee": ["fba_fee", "FBA($)", "FBA费用", "fba_fee_usd"],
    "new_hit_flag": ["new_hit_flag", "新品爆款标记", "新品标记"],
    "forbidden_category_flag": ["forbidden_category_flag", "禁入类目标记"],
    "product_concentration_top12": ["product_concentration_top12", "商品前12集中度"],
    "reject_reasons": ["reject_reasons", "淘汰原因"],
}


def load_export_records(path: Path, *, source_type: SourceType) -> list[dict[str, Any]]:
    dataframe = _read_dataframe(path)
    resolved = _resolve_columns(dataframe.columns.tolist())
    records: list[dict[str, Any]] = []
    for rank, row in enumerate(dataframe.to_dict(orient="records"), start=1):
        record: dict[str, Any] = {
            "source_type": source_type.value,
            "source_value": path.name,
            "source_rank": rank,
        }
        for target_key, source_column in resolved.items():
            if source_column is None:
                continue
            record[target_key] = row.get(source_column)
        record.setdefault("new_hit_flag", source_type == SourceType.AMAZON_NEW_RELEASES)
        record["asin"] = normalize_text(record.get("asin"))
        record["title"] = normalize_text(record.get("title")) or f"Export Candidate {rank}"
        record["category"] = normalize_text(record.get("category"))
        record["category_path"] = normalize_text(record.get("category_path"))
        record["brand"] = normalize_text(record.get("brand"))
        records.append(record)
    return [record for record in records if record.get("asin")]


def _read_dataframe(path: Path) -> pd.DataFrame:
    suffix = path.suffix.lower()
    if suffix == ".csv":
        return pd.read_csv(path)
    if suffix in {".xlsx", ".xls"}:
        return pd.read_excel(path)
    raise ValueError(f"unsupported export file type: {path.suffix}")


def _resolve_columns(columns: list[str]) -> dict[str, Optional[str]]:
    normalized_map = {column.strip().lower(): column for column in columns}
    resolved: dict[str, Optional[str]] = {}
    for target_key, aliases in COLUMN_ALIASES.items():
        resolved[target_key] = None
        for alias in aliases:
            column = normalized_map.get(alias.strip().lower())
            if column:
                resolved[target_key] = column
                break
    return resolved
