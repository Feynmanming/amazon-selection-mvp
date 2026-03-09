from __future__ import annotations

import json
import re
from datetime import date, datetime
from decimal import Decimal
from functools import lru_cache
from pathlib import Path
from typing import Any
from urllib.error import URLError
from urllib.parse import quote
from urllib.request import Request, urlopen

import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[2]
TRANSLATION_CACHE_PATH = PROJECT_ROOT / "data" / "ui_translation_cache.json"
TRANSLATABLE_FIELDS = {"title", "category", "primary_keyword"}
REMOTE_TRANSLATION_AVAILABLE = True
TRANSLATION_GLOSSARY = {
    "Beauty & Personal Care": "美容与个护",
    "Home & Kitchen": "家居厨房",
    "Sports & Outdoors": "运动户外",
    "Patio, Lawn & Garden": "庭院花园",
    "Pet Supplies": "宠物用品",
    "Automotive": "汽车用品",
    "Disposable Training Pads": "一次性训练垫",
    "Dog Training": "狗训练",
    "Cat Litter": "猫砂",
}


FIELD_LABELS = {
    "id": "ID",
    "asin": "ASIN",
    "amazon_link": "亚马逊链接",
    "title": "标题",
    "category": "类目",
    "brand": "品牌",
    "price": "售价(USD)",
    "currency": "币种",
    "primary_keyword": "主关键词",
    "selection_reason": "入选理由",
    "rejection_reason": "淘汰理由",
    "current_status": "当前状态",
    "is_priority": "优先级商品",
    "first_seen_at": "首次发现时间",
    "last_seen_at": "最近发现时间",
    "monthly_sales": "月销量",
    "sales_growth": "销量增速",
    "search_volume": "搜索量",
    "search_trend": "站内趋势",
    "google_trend_direction": "谷歌趋势",
    "trend_conflict_flag": "趋势冲突",
    "estimated_gross_margin": "预估毛利率",
    "margin_confidence": "毛利可信度",
    "total_score": "综合得分",
    "grade": "等级",
    "latest_validation": "最新卖家精灵验证",
    "latest_google_trend": "最新谷歌趋势验证",
    "latest_cost_estimate": "最新成本测算",
    "latest_score": "最新评分",
    "recent_decisions": "最近决策",
    "source_type": "来源类型",
    "source_value": "来源标识",
    "decision_stage": "决策阶段",
    "decision_result": "决策结果",
    "reason_tags": "理由标签",
    "reason_text": "补充说明",
    "operator_name": "操作人",
    "operator_id": "操作人ID",
    "decided_at": "决策时间",
    "product_id": "商品ID",
    "task_name": "任务名称",
    "task_type": "任务类型",
    "status": "任务状态",
    "started_at": "开始时间",
    "finished_at": "结束时间",
    "total_count": "总数",
    "success_count": "成功数",
    "failed_count": "失败数",
    "error_summary": "错误摘要",
    "payload": "任务负载",
    "raw_scan_records": "原始扫描记录数",
    "processed_products": "处理商品数",
    "push_batch_id": "推送批次ID",
    "last_execution_status": "最近执行状态",
    "pipeline_mode": "采集模式",
    "amazon_scan_mode": "Amazon扫描模式",
    "seller_sprite_scan_mode": "卖家精灵扫描模式",
    "seller_sprite_validation_mode": "卖家精灵验证模式",
    "scan_date": "扫描日期",
    "scan_time": "扫描时间",
    "due_now": "当前是否到点",
    "created_task_run_id": "创建任务ID",
    "executed_task_run_id": "执行任务ID",
    "created": "已创建",
    "executed": "已执行",
    "skipped_reason": "跳过原因",
    "today_scanned": "今日扫描",
    "today_blocked": "今日拦截",
    "today_validated": "今日验证",
    "today_trend_checked": "趋势校验",
    "today_pushed": "今日推送",
    "unread_push_items": "未读推送",
    "trend_conflicts": "趋势冲突",
    "pending_manual_reviews": "待人工看",
    "created_at": "创建时间",
    "updated_at": "更新时间",
    "batch_date": "推送日期",
    "channel": "推送渠道",
    "candidate_count": "候选数量",
    "sent_count": "发送数量",
    "send_status": "发送状态",
    "snapshot_path": "快照路径",
    "rank_position": "排序位置",
    "push_reason_summary": "推送理由摘要",
    "clicked_at": "点击时间",
    "gross_margin": "原始毛利率",
    "weight": "重量",
    "new_hit_flag": "新品爆款标记",
    "forbidden_category_flag": "禁入类目标记",
    "category_revenue": "类目月销售额",
    "category_revenue_pass": "类目规模通过",
    "product_concentration_top12": "商品前12集中度",
    "brand_concentration_top12": "品牌前12集中度",
    "reject_reasons": "淘汰原因",
    "pass_s0": "S0是否通过",
    "version_name": "版本名",
    "min_monthly_sales": "最低月销量",
    "min_sales_growth": "最低销量增速",
    "max_rating": "最高评分",
    "max_review_count": "最高评论数",
    "min_price": "最低售价",
    "min_estimated_gross_margin": "最低预估毛利率",
    "google_trends_geo": "谷歌趋势地区",
    "google_trends_windows": "谷歌趋势窗口",
    "daily_push_limit": "每日推送上限",
    "scan_time": "扫描时间",
    "enabled_source_types": "启用数据源",
    "is_active": "启用中",
    "category_name": "类目名称",
    "policy_level": "类目策略",
    "can_manual_override": "允许人工放行",
    "priority": "优先级",
    "current_cost_parameters": "当前成本参数",
    "active_fee_schedule": "当前FBA费用表",
    "effective_date": "生效日期",
    "headhaul_rmb_per_kg": "头程单价(人民币/kg)",
    "usd_cny_rate": "美元汇率",
    "default_referral_fee_rate": "默认佣金率",
    "notes": "备注",
    "marketplace": "站点",
    "source_file_path": "来源文件",
    "size_tier": "尺寸段",
    "weight_from_kg": "重量起点(kg)",
    "weight_to_kg": "重量终点(kg)",
    "fee_usd": "费用(USD)",
    "items": "明细",
    "validation_source": "验证来源",
    "rating": "评分",
    "review_count": "评论数",
    "days_on_market": "上架天数",
    "estimated_weight_kg": "预估重量(kg)",
    "seller_sprite_1688_url": "1688链接",
    "validation_status": "验证状态",
    "validation_error": "验证错误",
    "screenshot_path": "截图路径",
    "validated_at": "验证时间",
    "keyword": "关键词",
    "geo": "地区",
    "time_range": "时间窗口",
    "trend_direction_90d": "90天趋势",
    "trend_direction_12m": "12个月趋势",
    "seasonality_flag": "季节性标记",
    "trend_status": "趋势校验状态",
    "result_link": "趋势结果链接",
    "parameter_version_id": "成本参数版本ID",
    "fee_schedule_version_id": "费用表版本ID",
    "product_cost_usd": "产品成本(USD)",
    "product_cost_source": "产品成本来源",
    "headhaul_cost_usd": "头程成本(USD)",
    "fba_fee_usd": "FBA费用(USD)",
    "referral_fee_usd": "佣金(USD)",
    "margin_confidence": "毛利可信度",
    "is_manual_override": "人工覆盖",
    "manual_override_reason": "人工覆盖原因",
    "estimated_at": "测算时间",
    "demand_score": "需求分",
    "competition_score": "竞争分",
    "trend_score": "趋势分",
    "profit_score": "利润分",
    "score_version": "评分版本",
    "fba_fee": "FBA费用",
    "tdc_cost": "商品成本",
    "headhaul": "头程费用",
    "platform_fee": "平台费用",
    "return_reserve": "退货预留",
    "seeding": "测评预留",
    "ad_cost": "广告成本",
    "fx_loss": "汇损",
    "gross_profit": "毛利",
    "gross_margin_calc": "测算毛利率",
    "finance_pass": "财务通过",
    "est_month_revenue": "预估月销售额",
    "est_month_profit": "预估月利润",
    "initial_investment": "首批投入",
    "roi": "ROI",
    "roi_pass": "ROI通过",
    "kw_cluster_score": "关键词聚类分",
    "search_trend_score": "搜索趋势分",
    "product_concentration_score": "商品集中度分",
    "sales_stability_score": "销量稳定性分",
    "brand_concentration_score": "品牌集中度分",
    "seller_type_score": "卖家类型分",
    "category_gate": "类目Gate",
    "required_certs": "所需认证",
    "copy_gate_tips": "文案Gate提示",
    "patent_tips": "专利提示",
    "compliance_pass": "合规通过",
    "cr10": "CR10",
    "cr20": "CR20",
    "brand_top5_share": "品牌前5占比",
    "amz_share": "亚马逊自营占比",
    "risk_flag": "风险标记",
}


VALUE_LABELS = {
    "current_status": {
        "new": "新发现",
        "verifying": "验证中",
        "verified": "已验证",
        "ranked": "已评分",
        "pushed": "已推送",
        "manual_review": "待人工判断",
        "rejected": "已淘汰",
        "watchlist": "观察中",
        "next_round": "进入下一轮",
        "recommended": "推荐立项",
    },
    "decision_result": {
        "reject": "淘汰",
        "watch": "观察",
        "next_round": "进入下一轮",
        "recommend": "推荐立项",
    },
    "task_type": {
        "scan": "扫描",
        "category_gate": "类目门禁",
        "seller_sprite_validation": "卖家精灵验证",
        "google_trend_validation": "谷歌趋势验证",
        "cost_estimate": "成本测算",
        "scoring": "评分",
        "push": "推送",
        "import": "导入",
    },
    "status": {
        "pending": "待执行",
        "running": "执行中",
        "success": "成功",
        "partial_success": "部分成功",
        "failed": "失败",
        "cancelled": "已取消",
    },
    "send_status": {
        "pending": "待发送",
        "success": "发送成功",
        "failed": "发送失败",
    },
    "channel": {
        "system_inbox": "系统站内推送",
        "feishu": "飞书",
    },
    "policy_level": {
        "hard_block": "硬性禁做",
        "soft_block": "条件拦截",
        "preferred": "优先关注",
    },
    "source_type": {
        "amazon_new_releases": "亚马逊新品榜",
        "seller_sprite_rnd_new_rank": "卖家精灵研发新品榜",
        "seller_sprite_potential_single_variant": "卖家精灵潜力单变体",
        "seller_sprite_growth_rank": "卖家精灵销量飙升榜",
        "seller_sprite_potential_market": "卖家精灵潜力市场",
        "seller_sprite_unmet_market": "卖家精灵未被满足的市场",
        "category_scan": "类目扫描",
        "keyword_scan": "关键词扫描",
    },
    "pipeline_mode": {
        "sample": "样本模式",
        "hybrid": "混合模式",
    },
    "amazon_scan_mode": {
        "sample": "样本模式",
        "http_html": "HTTP抓取",
    },
    "seller_sprite_scan_mode": {
        "sample": "样本模式",
        "file_export": "导出文件",
        "product_research_api": "卖家精灵实时榜单",
    },
    "seller_sprite_validation_mode": {
        "sample": "样本模式",
        "browser_rpa": "浏览器RPA",
    },
    "due_now": {True: "是", False: "否"},
    "search_trend": {
        "up": "上升",
        "flat": "平稳",
        "down": "下降",
        "unknown": "未知",
    },
    "google_trend_direction": {
        "up": "上升",
        "flat": "平稳",
        "down": "下降",
        "unknown": "未知",
    },
    "trend_direction_90d": {
        "up": "上升",
        "flat": "平稳",
        "down": "下降",
        "unknown": "未知",
    },
    "trend_direction_12m": {
        "up": "上升",
        "flat": "平稳",
        "down": "下降",
        "unknown": "未知",
    },
    "trend_status": {
        "pending": "待执行",
        "running": "执行中",
        "success": "成功",
        "failed": "失败",
        "manual_override": "人工覆盖",
    },
    "validation_status": {
        "pending": "待执行",
        "running": "执行中",
        "success": "成功",
        "failed": "失败",
        "manual_override": "人工覆盖",
    },
    "margin_confidence": {
        "high": "高",
        "medium": "中",
        "low": "低",
    },
    "is_priority": {True: "是", False: "否"},
    "trend_conflict_flag": {True: "是", False: "否"},
    "seasonality_flag": {True: "是", False: "否"},
    "can_manual_override": {True: "是", False: "否"},
    "is_active": {True: "是", False: "否"},
    "is_manual_override": {True: "是", False: "否"},
    "new_hit_flag": {True: "是", False: "否"},
    "forbidden_category_flag": {True: "是", False: "否"},
    "category_revenue_pass": {True: "通过", False: "不通过"},
    "category_gate": {True: "通过", False: "拦截"},
    "compliance_pass": {True: "通过", False: "不通过"},
    "finance_pass": {True: "通过", False: "不通过"},
    "roi_pass": {True: "通过", False: "不通过"},
    "pass_s0": {True: "通过", False: "淘汰"},
}


def translate_field_name(field: str) -> str:
    if field.startswith("source_count__"):
        source_type = field.split("__", 1)[1]
        source_label = VALUE_LABELS.get("source_type", {}).get(source_type, source_type)
        return f"{source_label}数量"
    return FIELD_LABELS.get(field, field)


def translate_scalar(key: str, value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat(sep=" ", timespec="seconds") if isinstance(value, datetime) else value.isoformat()
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, bool):
        return VALUE_LABELS.get(key, {}).get(value, "是" if value else "否")
    if value is None:
        return "-"
    if key in TRANSLATABLE_FIELDS and isinstance(value, str):
        return translate_marketplace_text(value)
    return VALUE_LABELS.get(key, {}).get(value, value)


def translate_record(payload: dict[str, Any]) -> dict[str, Any]:
    translated: dict[str, Any] = {}
    for key, value in payload.items():
        label = translate_field_name(key)
        if isinstance(value, dict):
            translated[label] = translate_record(value)
        elif isinstance(value, list):
            translated[label] = translate_list(key, value)
        else:
            translated[label] = translate_scalar(key, value)
    return translated


def translate_list(parent_key: str, values: list[Any]) -> list[Any]:
    translated = []
    for value in values:
        if isinstance(value, dict):
            translated.append(translate_record(value))
        else:
            translated.append(translate_scalar(parent_key, value))
    return translated


def translate_dataframe(dataframe: pd.DataFrame) -> pd.DataFrame:
    translated = dataframe.copy()
    for column in translated.columns:
        translated[column] = translated[column].map(lambda value, key=column: translate_tabular_value(key, value))
    translated = translated.rename(columns=translate_field_name)
    return translated


def translate_tabular_value(key: str, value: Any) -> Any:
    if isinstance(value, dict):
        return translate_record(value)
    if isinstance(value, list):
        translated_items = translate_list(key, value)
        return ", ".join(str(item) for item in translated_items) if translated_items else "-"
    return translate_scalar(key, value)


@lru_cache(maxsize=2048)
def translate_marketplace_text(text: str) -> str:
    normalized = " ".join(str(text).split()).strip()
    if not normalized or not _should_translate_text(normalized):
        return normalized

    cache = _load_translation_cache()
    cached = cache.get(normalized)
    if cached:
        return cached

    translated = _translate_text_remote(normalized) or _translate_text_glossary(normalized) or normalized
    cache[normalized] = translated
    _save_translation_cache(cache)
    return translated


def _should_translate_text(text: str) -> bool:
    if re.search(r"[\u4e00-\u9fff]", text):
        return False
    if text.startswith("http://") or text.startswith("https://"):
        return False
    return bool(re.search(r"[A-Za-z]", text))


def _translate_text_remote(text: str) -> str | None:
    global REMOTE_TRANSLATION_AVAILABLE
    if not REMOTE_TRANSLATION_AVAILABLE:
        return None

    url = (
        "https://translate.googleapis.com/translate_a/single"
        f"?client=gtx&sl=auto&tl=zh-CN&dt=t&q={quote(text)}"
    )
    request = Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0 Safari/537.36"
            )
        },
    )
    try:
        with urlopen(request, timeout=1.5) as response:  # nosec B310
            payload = json.loads(response.read().decode("utf-8", errors="ignore"))
    except (URLError, TimeoutError, json.JSONDecodeError, OSError):
        REMOTE_TRANSLATION_AVAILABLE = False
        return None

    if not isinstance(payload, list) or not payload or not isinstance(payload[0], list):
        return None
    parts = []
    for item in payload[0]:
        if isinstance(item, list) and item:
            parts.append(str(item[0]))
    translated = "".join(parts).strip()
    return translated or None


def _translate_text_glossary(text: str) -> str | None:
    if text in TRANSLATION_GLOSSARY:
        return TRANSLATION_GLOSSARY[text]
    token_map = {
        "disposable": "一次性",
        "training": "训练",
        "pads": "垫",
        "dog": "狗",
        "cat": "猫",
        "brush": "刷",
        "grooming": "梳理",
        "pet": "宠物",
        "home": "家居",
        "kitchen": "厨房",
        "sports": "运动",
        "outdoors": "户外",
        "garden": "花园",
        "beauty": "美容",
        "automotive": "汽车",
    }
    replaced = text
    matched = False
    for source, target in token_map.items():
        pattern = re.compile(rf"\b{re.escape(source)}\b", re.IGNORECASE)
        if pattern.search(replaced):
            replaced = pattern.sub(target, replaced)
            matched = True
    if not matched:
        return None
    replaced = re.sub(r"\s+", " ", replaced).strip()
    return replaced


def _load_translation_cache() -> dict[str, str]:
    if not TRANSLATION_CACHE_PATH.exists():
        return {}
    try:
        payload = json.loads(TRANSLATION_CACHE_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {}
    if not isinstance(payload, dict):
        return {}
    return {str(key): str(value) for key, value in payload.items()}


def _save_translation_cache(cache: dict[str, str]) -> None:
    try:
        TRANSLATION_CACHE_PATH.parent.mkdir(parents=True, exist_ok=True)
        TRANSLATION_CACHE_PATH.write_text(
            json.dumps(cache, ensure_ascii=False, indent=2, sort_keys=True),
            encoding="utf-8",
        )
    except Exception:
        return
