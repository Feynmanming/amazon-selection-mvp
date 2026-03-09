from __future__ import annotations

from dataclasses import asdict
from typing import Dict, List, Tuple

import numpy as np
import pandas as pd

from src.constants import (
    CANONICAL_COLUMN_MAP,
    CERT_RULES,
    FORBIDDEN_CATEGORY_KEYWORDS,
    Thresholds,
)


def _match_column(df: pd.DataFrame, aliases: List[str]) -> str | None:
    existing = {c.lower(): c for c in df.columns}
    for alias in aliases:
        if alias.lower() in existing:
            return existing[alias.lower()]
    return None


def normalize_columns(df: pd.DataFrame) -> Tuple[pd.DataFrame, Dict[str, str]]:
    mapped = {}
    for canonical, aliases in CANONICAL_COLUMN_MAP.items():
        col = _match_column(df, aliases)
        if col:
            mapped[canonical] = col

    normalized = pd.DataFrame(index=df.index)
    for canonical, source in mapped.items():
        normalized[canonical] = df[source]

    return normalized, mapped


def _to_numeric(df: pd.DataFrame, cols: List[str]) -> pd.DataFrame:
    for col in cols:
        if col in df.columns:
            df[col] = (
                df[col]
                .astype(str)
                .str.replace("%", "", regex=False)
                .str.replace(",", "", regex=False)
                .str.strip()
            )
            df[col] = pd.to_numeric(df[col], errors="coerce")
    return df


def preprocess(df: pd.DataFrame) -> pd.DataFrame:
    numeric_cols = [
        "monthly_sales",
        "sales_growth",
        "rating",
        "price",
        "review_count",
        "gross_margin",
        "days_on_market",
        "monthly_revenue",
        "fba_fee",
        "weight",
        "tdc_cost",
    ]
    df = _to_numeric(df.copy(), numeric_cols)
    for text_col in ["category", "category_path", "brand", "buybox_type", "shipping_type", "title"]:
        if text_col in df.columns:
            df[text_col] = df[text_col].fillna("").astype(str)

    # Some exports encode rates as fractions (0.24 means 24%).
    for rate_col in ["sales_growth", "gross_margin"]:
        if rate_col in df.columns:
            s = pd.to_numeric(df[rate_col], errors="coerce")
            if s.notna().any() and s.quantile(0.95) <= 1.5:
                df[rate_col] = s * 100
    return df


def add_s0_features(df: pd.DataFrame, t: Thresholds) -> pd.DataFrame:
    out = df.copy()

    if {"days_on_market", "monthly_sales"}.issubset(out.columns):
        out["new_hit_flag"] = (out["days_on_market"] < 180) & (out["monthly_sales"] > 500)
    else:
        out["new_hit_flag"] = False

    if "category_path" in out.columns:
        pattern = "|".join(FORBIDDEN_CATEGORY_KEYWORDS)
        out["forbidden_category_flag"] = out["category_path"].str.contains(pattern, case=False, na=False)
    else:
        out["forbidden_category_flag"] = False

    if {"category", "monthly_revenue"}.issubset(out.columns):
        cate_revenue = out.groupby("category")["monthly_revenue"].transform("sum")
        out["category_revenue"] = cate_revenue
        out["category_revenue_pass"] = cate_revenue > t.min_category_revenue
    else:
        out["category_revenue"] = np.nan
        out["category_revenue_pass"] = True

    if {"category", "monthly_sales"}.issubset(out.columns):
        out["product_concentration_top12"] = (
            out.groupby("category", group_keys=False)["monthly_sales"].apply(_group_topn_ratio, n=12).reindex(out.index)
        )
    else:
        out["product_concentration_top12"] = np.nan

    if {"category", "brand", "monthly_sales"}.issubset(out.columns):
        brand_ratio_map = {}
        for category, group in out.groupby("category"):
            total = group["monthly_sales"].sum()
            if total > 0:
                ratio = (
                    group.groupby("brand")["monthly_sales"]
                    .sum()
                    .sort_values(ascending=False)
                    .head(12)
                    .sum()
                    / total
                )
            else:
                ratio = np.nan
            brand_ratio_map[category] = ratio
        out["brand_concentration_top12"] = out["category"].map(brand_ratio_map)
    else:
        out["brand_concentration_top12"] = np.nan

    return out


def _group_topn_ratio(series: pd.Series, n: int) -> pd.Series:
    total = series.sum()
    ratio = (series.sort_values(ascending=False).head(n).sum() / total) if total > 0 else np.nan
    return pd.Series([ratio] * len(series), index=series.index)


def run_s0_filter(df: pd.DataFrame, t: Thresholds) -> Tuple[pd.DataFrame, pd.DataFrame]:
    d = add_s0_features(df, t)

    reasons: List[pd.Series] = []
    if "monthly_sales" in d.columns:
        reasons.append(np.where(d["monthly_sales"] <= t.min_monthly_sales, "月销量不足", ""))
    if "sales_growth" in d.columns:
        reasons.append(np.where(d["sales_growth"] <= t.min_sales_growth, "销量增长率不足", ""))
    if "rating" in d.columns:
        reasons.append(np.where(d["rating"] >= t.max_rating, "评分过高（痛点空间不足）", ""))
    if "price" in d.columns:
        reasons.append(np.where(d["price"] <= t.min_price, "价格过低", ""))
    if "review_count" in d.columns:
        reasons.append(np.where(d["review_count"] >= t.max_review_count, "评论数过高", ""))
    if "gross_margin" in d.columns:
        reasons.append(np.where(d["gross_margin"] <= t.min_gross_margin, "毛利率不足", ""))

    reasons.append(np.where(d["forbidden_category_flag"], "命中禁入类目", ""))
    reasons.append(np.where(~d["category_revenue_pass"], "类目规模不足", ""))

    reason_array = np.vstack(reasons) if reasons else np.array([[""]] * len(d))
    d["reject_reasons"] = pd.DataFrame(reason_array).T.apply(lambda row: "；".join([x for x in row if x]), axis=1)
    d["pass_s0"] = d["reject_reasons"] == ""

    passed = d[d["pass_s0"]].copy()
    rejected = d[~d["pass_s0"]].copy()
    return passed, rejected


def s2_market_concentration(df: pd.DataFrame) -> pd.DataFrame:
    required = {"category", "monthly_sales", "brand", "buybox_type"}
    missing = required.difference(df.columns)
    if missing:
        return pd.DataFrame()

    rows = []
    for category, g in df.groupby("category"):
        sales_sorted = g["monthly_sales"].sort_values(ascending=False)
        total = sales_sorted.sum()
        if total <= 0:
            continue

        cr10 = sales_sorted.head(10).sum() / total
        cr20 = sales_sorted.head(20).sum() / total
        brand5 = g.groupby("brand")["monthly_sales"].sum().sort_values(ascending=False).head(5).sum() / total
        amz_share = g["buybox_type"].str.contains("AMZ|自营", case=False, na=False).mean()

        rows.append(
            {
                "category": category,
                "cr10": cr10,
                "cr20": cr20,
                "brand_top5_share": brand5,
                "amz_share": amz_share,
                "risk_flag": _s2_risk_flag(cr10, cr20, brand5, amz_share),
            }
        )
    if not rows:
        return pd.DataFrame(columns=["category", "cr10", "cr20", "brand_top5_share", "amz_share", "risk_flag"])
    return pd.DataFrame(rows).sort_values("cr10", ascending=False)


def _s2_risk_flag(cr10: float, cr20: float, brand5: float, amz_share: float) -> str:
    flags = []
    if cr10 > 0.5:
        flags.append("CR10>50%")
    if cr20 > 0.7:
        flags.append("CR20>70%")
    if brand5 > 0.5:
        flags.append("品牌壁垒高")
    if amz_share > 0.6:
        flags.append("AMZ自营过高")
    return " / ".join(flags) if flags else "通过"


def _estimate_headhaul(weight: float, size_tier: str) -> float:
    base = 1.2
    if pd.isna(weight):
        weight = 0.5
    if weight <= 0.5:
        weight_cost = 1.0
    elif weight <= 1.0:
        weight_cost = 2.0
    elif weight <= 2.0:
        weight_cost = 3.5
    else:
        weight_cost = 5.0
    tier_factor = 1.0
    if isinstance(size_tier, str):
        if "large" in size_tier.lower() or "大" in size_tier:
            tier_factor = 1.4
        elif "small" in size_tier.lower() or "小" in size_tier:
            tier_factor = 0.9
    return round((base + weight_cost) * tier_factor, 2)


def s3_finance(df: pd.DataFrame, t: Thresholds) -> pd.DataFrame:
    required = {"price"}
    if not required.issubset(df.columns):
        return pd.DataFrame()

    d = df.copy()
    d["fba_fee"] = d["fba_fee"].fillna(0) if "fba_fee" in d.columns else 0
    d["tdc_cost"] = d["tdc_cost"].fillna(d["price"] * 0.1) if "tdc_cost" in d.columns else d["price"] * 0.1
    d["headhaul"] = d.apply(
        lambda x: _estimate_headhaul(x.get("weight", np.nan), x.get("size_tier", "")),
        axis=1,
    )
    d["platform_fee"] = d["price"] * t.platform_fee_pct / 100
    d["return_reserve"] = d["price"] * t.return_reserve_pct / 100
    d["seeding"] = d["price"] * t.seeding_pct / 100
    d["ad_cost"] = d["price"] * t.ad_pct / 100
    d["fx_loss"] = d["price"] * t.fx_loss_pct / 100

    cost_cols = [
        "tdc_cost",
        "headhaul",
        "fba_fee",
        "platform_fee",
        "return_reserve",
        "seeding",
        "ad_cost",
        "fx_loss",
    ]
    d["gross_profit"] = d["price"] - d[cost_cols].sum(axis=1)
    d["gross_margin_calc"] = d["gross_profit"] / d["price"]
    d["finance_pass"] = d["gross_margin_calc"] > 0.40

    if "monthly_sales" in d.columns:
        d["est_month_revenue"] = d["monthly_sales"] * d["price"]
        d["est_month_profit"] = d["monthly_sales"] * d["gross_profit"]
    else:
        d["est_month_revenue"] = np.nan
        d["est_month_profit"] = np.nan

    d["initial_investment"] = t.default_order_qty * (d["tdc_cost"] + d["headhaul"])
    d["roi"] = (d["est_month_profit"] - d["initial_investment"]) / d["initial_investment"]
    d["roi_pass"] = d["roi"] > (t.roi_pass_pct / 100)
    return d


def s3_radar_scores(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    if d.empty:
        return d

    d["kw_cluster_score"] = _quantile_score(d.get("review_count"), reverse=True)
    d["search_trend_score"] = _quantile_score(d.get("sales_growth"))
    d["product_concentration_score"] = _ratio_to_score(d.get("product_concentration_top12"))
    d["sales_stability_score"] = _stability_score(d.get("sales_growth"))
    d["brand_concentration_score"] = _ratio_to_score(d.get("brand_concentration_top12"))
    d["seller_type_score"] = _seller_type_score(d.get("buybox_type"))
    return d


def _quantile_score(series: pd.Series | None, reverse: bool = False) -> pd.Series:
    if series is None:
        return pd.Series(dtype=float)
    s = pd.to_numeric(series, errors="coerce")
    ranked = s.rank(pct=True)
    score = (1 - ranked) * 9 + 1 if reverse else ranked * 9 + 1
    return score.round(2)


def _ratio_to_score(series: pd.Series | None) -> pd.Series:
    if series is None:
        return pd.Series(dtype=float)
    s = pd.to_numeric(series, errors="coerce")
    score = (1 - s.clip(0, 1)) * 9 + 1
    return score.round(2)


def _stability_score(growth_series: pd.Series | None) -> pd.Series:
    if growth_series is None:
        return pd.Series(dtype=float)
    s = pd.to_numeric(growth_series, errors="coerce").fillna(0)
    # growth volatility proxy: closer to moderate range gets better score.
    deviation = (s - s.median()).abs()
    max_dev = deviation.max() if deviation.max() else 1.0
    score = 10 - (deviation / max_dev * 9)
    return score.round(2)


def _seller_type_score(series: pd.Series | None) -> pd.Series:
    if series is None:
        return pd.Series(dtype=float)
    text = series.fillna("").astype(str)
    amz = text.str.contains("AMZ|自营", case=False, na=False).astype(int)
    fbm = text.str.contains("FBM", case=False, na=False).astype(int)
    fba = text.str.contains("FBA", case=False, na=False).astype(int)
    score = 7 + fba * 2 - amz * 5 - fbm * 1
    return score.clip(1, 10)


def compliance_scan(df: pd.DataFrame) -> pd.DataFrame:
    d = df.copy()
    category_text = (d.get("category_path", "") + " " + d.get("title", "")).astype(str)
    d["category_gate"] = ~category_text.str.contains("|".join(FORBIDDEN_CATEGORY_KEYWORDS), case=False, na=False)

    certs: List[str] = []
    for txt in category_text:
        hit = []
        for kw, rules in CERT_RULES.items():
            if kw.lower() in txt.lower():
                hit.extend(rules)
        certs.append(",".join(sorted(set(hit))) if hit else "常规类目")
    d["required_certs"] = certs

    d["copy_gate_tips"] = "禁用词检查：cure / FDA approved / guaranteed（需人工复核）"
    d["patent_tips"] = "建议人工检索：USPTO / Google Patents / WIPO"
    d["compliance_pass"] = d["category_gate"]
    return d


def build_summary_cards(total: int, passed: int) -> Dict[str, float]:
    reject = total - passed
    return {
        "上传总数": total,
        "通过数": passed,
        "淘汰数": reject,
        "通过率": round((passed / total * 100) if total else 0, 2),
    }


def thresholds_to_dict(t: Thresholds) -> Dict[str, float]:
    return asdict(t)
