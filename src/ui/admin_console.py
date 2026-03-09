from __future__ import annotations

from contextlib import contextmanager
from datetime import date
from typing import Iterator, Optional

import pandas as pd
import streamlit as st
from sqlalchemy import select

from src.db.config import get_database_url
from src.db.enums import DecisionResult, PolicyLevel, SourceType, preferred_scan_source_types
from src.db.models import Product
from src.db.queries import (
    create_product_decision,
    create_scan_task_run,
    fetch_active_cost_parameters,
    fetch_active_rule_config,
    fetch_category_gate_rules,
    fetch_dashboard_overview,
    fetch_decisions_page,
    fetch_product_detail,
    fetch_system_inbox,
    fetch_products_page,
    fetch_push_batch_detail,
    fetch_push_batches_page,
    fetch_task_runs_page,
    mark_push_item_read,
    retry_task_run,
    save_category_gate_rule,
)
from src.db.session import build_engine, build_session_factory
from src.db.seed import ensure_category_rules, ensure_users
from src.tasks.executor import execute_pending_task_runs, execute_task_run
from src.tasks.scheduler import run_scheduler_cycle
from src.ui.i18n import translate_dataframe, translate_field_name, translate_marketplace_text, translate_record


@st.cache_resource
def get_admin_session_factory():
    engine = build_engine(get_database_url())
    return build_session_factory(engine)


@contextmanager
def db_session() -> Iterator:
    session = get_admin_session_factory()()
    try:
        yield session
    finally:
        session.close()


def render_admin_console() -> None:
    st.subheader("MVP 管理台")
    st.caption("任务中心、候选池、推送、人工决策与规则配置的本地运营后台")

    try:
        with db_session() as session:
            overview = fetch_dashboard_overview(session)
    except Exception as exc:  # pragma: no cover - streamlit UI guard
        st.error(f"数据库不可用：{exc}")
        st.info("先执行 `python3 -m src.db.init_db --with-seed` 初始化本地数据库。")
        return

    render_overview_cards(overview)

    tabs = st.tabs(["任务中心", "候选池", "人工决策", "系统推送", "规则配置"])
    with tabs[0]:
        render_tasks_tab()
    with tabs[1]:
        render_products_tab()
    with tabs[2]:
        render_decisions_tab()
    with tabs[3]:
        render_push_batches_tab()
    with tabs[4]:
        render_config_tab()


def render_overview_cards(overview: dict[str, int]) -> None:
    columns = st.columns(8)
    metrics = [
        ("今日扫描", overview["today_scanned"]),
        ("今日拦截", overview["today_blocked"]),
        ("今日验证", overview["today_validated"]),
        ("趋势校验", overview["today_trend_checked"]),
        ("今日推送", overview["today_pushed"]),
        ("未读推送", overview["unread_push_items"]),
        ("趋势冲突", overview["trend_conflicts"]),
        ("待人工看", overview["pending_manual_reviews"]),
    ]
    for column, (label, value) in zip(columns, metrics):
        column.metric(label, int(value))


def render_products_tab() -> None:
    st.markdown("### 候选池")
    filter_col1, filter_col2, filter_col3, filter_col4, filter_col5 = st.columns(5)
    status_options = [
        ("全部", None),
        ("推荐立项", "recommended"),
        ("进入下一轮", "next_round"),
        ("观察中", "watchlist"),
        ("已淘汰", "rejected"),
        ("待人工判断", "manual_review"),
    ]
    status_label = filter_col1.selectbox("状态", [label for label, _ in status_options], index=0)
    grade = filter_col2.selectbox("等级", ["全部", "S", "A", "B", "C"], index=0)
    category = filter_col3.text_input("类目精确匹配", value="")
    priority = filter_col4.selectbox("优先级", ["全部", "仅优先", "非优先"], index=0)
    trend_conflict = filter_col5.selectbox("趋势冲突", ["全部", "有冲突", "无冲突"], index=0)

    page_col1, page_col2 = st.columns([1, 1])
    page = int(page_col1.number_input("页码", min_value=1, value=1, step=1))
    page_size = int(page_col2.selectbox("每页数量", [10, 20, 50, 100], index=1))

    with db_session() as session:
        items, total = fetch_products_page(
            session,
            page=page,
            page_size=page_size,
            status=dict(status_options)[status_label],
            category=category or None,
            grade=None if grade == "全部" else grade,
            is_priority=_priority_filter(priority),
            trend_conflict=_trend_conflict_filter(trend_conflict),
        )

    st.caption(f"当前结果：{total} 条")
    if items:
        dataframe = translate_dataframe(pd.DataFrame(items))
        st.dataframe(
            dataframe,
            use_container_width=True,
            hide_index=True,
            column_config={
                translate_field_name("amazon_link"): st.column_config.LinkColumn(
                    translate_field_name("amazon_link"),
                    display_text="打开 Amazon",
                )
            },
        )
    else:
        st.info("当前筛选条件下没有商品。")
        return

    labels = {
        f"{item['id']} | {item['asin']} | {truncate_text(item['title'], 72)}": item["id"] for item in items
    }
    selected_label = st.selectbox("查看商品详情", list(labels.keys()))
    selected_product_id = labels[selected_label]

    with db_session() as session:
        detail = fetch_product_detail(session, selected_product_id)

    if not detail:
        st.warning("商品详情不存在。")
        return

    render_product_detail(detail)


def render_product_detail(detail: dict) -> None:
    st.markdown("### 商品详情")
    col1, col2 = st.columns([2, 1])
    with col1:
        st.write(
            translate_record(
                {
                    "asin": detail["asin"],
                    "title": translate_marketplace_text(detail["title"]),
                    "category": translate_marketplace_text(detail["category"] or "-"),
                    "brand": detail["brand"],
                    "current_status": detail["current_status"],
                    "primary_keyword": translate_marketplace_text(detail["primary_keyword"] or "-"),
                }
            )
        )
    with col2:
        st.write(
            translate_record(
                {
                    "price": detail["price"],
                    "source_type": detail["source_type"],
                    "source_value": detail["source_value"],
                    "is_priority": detail["is_priority"],
                }
            )
        )
        if detail.get("amazon_link"):
            st.link_button("打开 Amazon 商品页", detail["amazon_link"], use_container_width=True)

    reason_col1, reason_col2 = st.columns(2)
    reason_col1.info(f"入选理由：{detail.get('selection_reason') or '-'}")
    reason_col2.info(f"淘汰理由：{detail.get('rejection_reason') or '-'}")

    expanders = [
        ("卖家精灵验证", detail.get("latest_validation")),
        ("Google Trends", detail.get("latest_google_trend")),
        ("成本测算", detail.get("latest_cost_estimate")),
        ("最新评分", detail.get("latest_score")),
    ]
    for title, payload in expanders:
        with st.expander(title, expanded=False):
            if payload:
                st.json(translate_record(payload))
            else:
                st.caption("暂无数据")

    st.markdown("#### 历史决策")
    decision_rows = detail.get("recent_decisions", [])
    if decision_rows:
        st.dataframe(translate_dataframe(pd.DataFrame(decision_rows)), use_container_width=True, hide_index=True)
    else:
        st.caption("暂无人工决策")

    st.markdown("#### 提交人工决策")
    with st.form(f"decision_form_{detail['id']}"):
        decision_stage = st.text_input("决策阶段", value="manual_review")
        decision_options = [
            ("淘汰", DecisionResult.REJECT.value),
            ("观察", DecisionResult.WATCH.value),
            ("进入下一轮", DecisionResult.NEXT_ROUND.value),
            ("推荐立项", DecisionResult.RECOMMEND.value),
        ]
        decision_label = st.selectbox("决策结果", [label for label, _ in decision_options])
        reason_tags_raw = st.text_input("理由标签（逗号分隔）", value="")
        reason_text = st.text_area("补充说明", value="")
        operator_name = st.text_input("操作人", value="Streamlit Operator")
        submitted = st.form_submit_button("保存决策")

    if submitted:
        decision_result = dict(decision_options)[decision_label]
        reason_tags = [item.strip() for item in reason_tags_raw.split(",") if item.strip()]
        if decision_result == DecisionResult.REJECT.value and not reason_tags:
            st.error("`reject` 必须至少填写一个理由标签。")
            return
        if decision_result == DecisionResult.RECOMMEND.value and not reason_text.strip():
            st.error("`recommend` 必须填写补充说明。")
            return
        with db_session() as session:
            result = create_product_decision(
                session,
                product_id=detail["id"],
                decision_stage=decision_stage,
                decision_result=DecisionResult(decision_result),
                reason_tags=reason_tags,
                reason_text=reason_text or None,
                operator_name=operator_name,
            )
            session.commit()
        translated_result = translate_record(
            {"decision_result": result["decision_result"], "current_status": result["current_status"]}
        )
        st.success(
            f"已保存决策：{translated_result['决策结果']} -> {translated_result['当前状态']}"
        )
        st.rerun()


def render_tasks_tab() -> None:
    st.markdown("### 任务中心")
    st.caption("运行每日调度后，系统会扫描美国站 Amazon 新品榜与卖家精灵实时榜单，并在下方记录各榜单扫描数量。")

    schedule_col1, schedule_col2, schedule_col3 = st.columns([1, 1, 2])
    if schedule_col1.button("运行每日调度"):
        result = run_scheduler_cycle(get_admin_session_factory(), execute=True, allow_early=True)
        translated = translate_record(
            {
                "created": "yes" if result.created else "no",
                "executed": "yes" if result.executed else "no",
                "skipped_reason": result.skipped_reason or "-",
            }
        )
        if result.created or result.executed:
            schedule_col3.success(
                f"调度完成：创建={result.created}，执行={result.executed}，"
                f"任务ID={result.executed_task_run_id or result.created_task_run_id}"
            )
        else:
            schedule_col3.info(f"调度未执行：{result.skipped_reason}")
        st.rerun()
    if schedule_col2.button("仅创建今日调度任务"):
        result = run_scheduler_cycle(get_admin_session_factory(), execute=False, allow_early=True)
        if result.created or result.executed:
            schedule_col3.success(
                f"已创建今日任务：任务ID={result.executed_task_run_id or result.created_task_run_id}"
            )
        else:
            schedule_col3.info(f"未创建新任务：{result.skipped_reason}")
        st.rerun()

    pending_col1, pending_col2 = st.columns([1, 3])
    if pending_col1.button("执行 1 个待处理任务"):
        results = execute_pending_task_runs(get_admin_session_factory(), limit=1)
        if results:
            translated = translate_record({"status": results[0]["status"]})
            pending_col2.success(
                f"已执行任务 #{results[0]['task_run_id']}，状态 {translated['任务状态']}，"
                f"处理 {results[0]['processed_products']} 个商品。"
            )
            st.rerun()
        else:
            pending_col2.info("当前没有待处理扫描任务。")

    with st.form("scan_task_form"):
        source_options = [
            ("亚马逊美国站新品榜", SourceType.AMAZON_NEW_RELEASES.value),
            ("卖家精灵研发新品榜", SourceType.SELLER_SPRITE_RND_NEW_RANK.value),
            ("卖家精灵潜力单变体", SourceType.SELLER_SPRITE_POTENTIAL_SINGLE_VARIANT.value),
            ("卖家精灵销量飙升榜", SourceType.SELLER_SPRITE_GROWTH_RANK.value),
            ("卖家精灵潜力市场", SourceType.SELLER_SPRITE_POTENTIAL_MARKET.value),
            ("卖家精灵未被满足的市场", SourceType.SELLER_SPRITE_UNMET_MARKET.value),
        ]
        default_sources = preferred_scan_source_types([value for _, value in source_options])
        default_labels = [label for label, value in source_options if value in default_sources]
        source_types = st.multiselect(
            "扫描来源",
            [label for label, _ in source_options],
            default=default_labels,
        )
        force = st.checkbox("强制执行", value=False)
        create_task = st.form_submit_button("创建扫描任务")

    if create_task:
        source_value_map = {label: value for label, value in source_options}
        resolved_sources = preferred_scan_source_types([source_value_map[label] for label in source_types])
        with db_session() as session:
            result = create_scan_task_run(
                session,
                source_types=resolved_sources,
                force=force,
            )
            session.commit()
        translated = translate_record({"status": result["status"]})
        st.success(f"已创建扫描任务 #{result['task_run_id']}，状态 {translated['任务状态']}")
        st.rerun()

    filter_col1, filter_col2, filter_col3 = st.columns(3)
    task_type_options = [
        ("全部", None),
        ("扫描", "scan"),
        ("导入", "import"),
        ("评分", "scoring"),
        ("推送", "push"),
        ("卖家精灵验证", "seller_sprite_validation"),
        ("谷歌趋势验证", "google_trend_validation"),
    ]
    task_status_options = [
        ("全部", None),
        ("待执行", "pending"),
        ("执行中", "running"),
        ("成功", "success"),
        ("部分成功", "partial_success"),
        ("失败", "failed"),
        ("已取消", "cancelled"),
    ]
    task_type_label = filter_col1.selectbox("任务类型", [label for label, _ in task_type_options], index=0)
    task_status_label = filter_col2.selectbox("任务状态", [label for label, _ in task_status_options], index=0)
    page_size = int(filter_col3.selectbox("任务页大小", [10, 20, 50], index=1))

    with db_session() as session:
        tasks, total = fetch_task_runs_page(
            session,
            page=1,
            page_size=page_size,
            task_type=dict(task_type_options)[task_type_label],
            status=dict(task_status_options)[task_status_label],
        )

    st.caption(f"任务总数：{total}")
    if tasks:
        task_df = translate_dataframe(pd.DataFrame(tasks))
        st.dataframe(task_df, use_container_width=True, hide_index=True)

        retryable_ids = [task["id"] for task in tasks]
        executable_ids = [
            task["id"]
            for task in tasks
            if task["task_type"] == "scan" and task["status"] in {"pending", "failed"}
        ]
        action_col1, action_col2 = st.columns(2)
        retry_task_id = action_col1.selectbox("重试任务", retryable_ids)
        if action_col1.button("创建重试任务"):
            with db_session() as session:
                result = retry_task_run(session, retry_task_id)
                session.commit()
            translated = translate_record({"status": result["status"]})
            st.success(f"已创建重试任务 #{result['task_run_id']}，状态 {translated['任务状态']}")
            st.rerun()

        if executable_ids:
            execute_task_id = action_col2.selectbox("执行指定任务", executable_ids)
            if action_col2.button("执行指定任务"):
                with db_session() as session:
                    try:
                        result = execute_task_run(session, execute_task_id)
                    except ValueError as exc:
                        st.error(str(exc))
                    else:
                        translated = translate_record({"status": result["status"]})
                        st.success(
                            f"任务 #{result['task_run_id']} 执行完成，状态 {translated['任务状态']}，"
                            f"新增扫描 {result['raw_scan_records']} 条。"
                        )
                        st.rerun()
        else:
            action_col2.info("当前页没有可执行的扫描任务。")
    else:
        st.info("暂无任务记录。")


def render_decisions_tab() -> None:
    st.markdown("### 人工决策")
    col1, col2, col3, col4 = st.columns(4)
    decision_result = col1.selectbox(
        "结果筛选",
        ["全部", "淘汰", "观察", "进入下一轮", "推荐立项"],
        index=0,
    )
    operator_name = col2.text_input("操作人包含", value="")
    date_from = col3.date_input("开始日期", value=None)
    date_to = col4.date_input("结束日期", value=None)

    decision_filter_map = {
        "全部": None,
        "淘汰": "reject",
        "观察": "watch",
        "进入下一轮": "next_round",
        "推荐立项": "recommend",
    }
    with db_session() as session:
        items, total = fetch_decisions_page(
            session,
            page=1,
            page_size=50,
            decision_result=decision_filter_map[decision_result],
            operator_name=operator_name or None,
            date_from=coerce_streamlit_date(date_from),
            date_to=coerce_streamlit_date(date_to),
        )

    st.caption(f"决策记录：{total} 条")
    if items:
        st.dataframe(translate_dataframe(pd.DataFrame(items)), use_container_width=True, hide_index=True)
    else:
        st.info("暂无符合条件的决策记录。")


def render_push_batches_tab() -> None:
    st.markdown("### 系统推送")
    filter_col1, filter_col2 = st.columns(2)
    unread_only = filter_col1.checkbox("只看未读", value=True)
    inbox_limit = int(filter_col2.selectbox("推送展示条数", [10, 20, 50], index=1))

    with db_session() as session:
        inbox = fetch_system_inbox(session, unread_only=unread_only, limit=inbox_limit)

    st.caption(f"站内推送未读：{inbox['unread_count']} 条")
    if inbox["items"]:
        st.dataframe(translate_dataframe(pd.DataFrame(inbox["items"])), use_container_width=True, hide_index=True)
        selected_inbox_id = st.selectbox("选择推送消息", [item["id"] for item in inbox["items"]], key="selected_inbox_id")
        selected_inbox_item = next(item for item in inbox["items"] if item["id"] == selected_inbox_id)
        inbox_action_col1, inbox_action_col2 = st.columns(2)
        if inbox_action_col1.button("标记为已读"):
            with db_session() as session:
                result = mark_push_item_read(session, selected_inbox_id)
                session.commit()
            st.success(f"已读时间：{translate_record(result)['点击时间']}")
            st.rerun()
        if inbox_action_col2.button("打开关联商品"):
            with db_session() as session:
                detail = fetch_product_detail(session, selected_inbox_item["product_id"])
            if detail:
                render_product_detail(detail)
    else:
        st.info("当前没有站内推送消息。")

    st.markdown("#### 历史推送批次")
    with db_session() as session:
        batches, total = fetch_push_batches_page(session, page=1, page_size=20)

    st.caption(f"推送批次：{total} 条")
    if not batches:
        st.info("暂无推送记录。")
        return

    st.dataframe(translate_dataframe(pd.DataFrame(batches)), use_container_width=True, hide_index=True)
    selected_batch_id = st.selectbox("查看批次详情", [batch["id"] for batch in batches])
    with db_session() as session:
        detail = fetch_push_batch_detail(session, selected_batch_id)

    if detail:
        st.json(
            translate_record(
                {
                    "id": detail["id"],
                    "batch_date": str(detail["batch_date"]),
                    "channel": detail["channel"],
                    "candidate_count": detail["candidate_count"],
                    "sent_count": detail["sent_count"],
                    "send_status": detail["send_status"],
                }
            )
        )
        st.dataframe(translate_dataframe(pd.DataFrame(detail["items"])), use_container_width=True, hide_index=True)


def render_config_tab() -> None:
    st.markdown("### 规则配置")
    with db_session() as session:
        admin_user = ensure_users(session)
        ensure_category_rules(session, admin_user.id)
        session.commit()
        rules = fetch_active_rule_config(session)
        category_gates = fetch_category_gate_rules(session)
        cost_parameters = fetch_active_cost_parameters(session)
        categories = session.execute(
            select(Product.category).where(Product.category.is_not(None)).distinct().order_by(Product.category.asc())
        ).scalars().all()

    col1, col2 = st.columns(2)
    with col1:
        st.markdown("#### 当前规则")
        st.json(translate_record(rules or {}))
        st.markdown("#### 可用类目样本")
        st.write(categories[:100])
    with col2:
        st.markdown("#### 成本参数")
        st.json(translate_record(cost_parameters))

    block_rules = [rule for rule in category_gates if rule["policy_level"] != PolicyLevel.PREFERRED.value]
    preferred_rules = [rule for rule in category_gates if rule["policy_level"] == PolicyLevel.PREFERRED.value]

    st.markdown("#### 不做类目表")
    st.caption("系统扫描时会按这张表自动淘汰商品。支持直接在这里修改。")
    if block_rules:
        st.dataframe(translate_dataframe(pd.DataFrame(block_rules)), use_container_width=True, hide_index=True)
    else:
        st.info("暂无不做类目规则。")

    editable_rule_map = {
        f"{rule['id']} | {rule['category_name']}": rule for rule in block_rules
    }
    if editable_rule_map:
        selected_rule_label = st.selectbox("选择要编辑的不做类目", list(editable_rule_map.keys()))
        selected_rule = editable_rule_map[selected_rule_label]
        with st.form("edit_category_gate_rule"):
            category_name = st.text_input("类目关键词", value=selected_rule["category_name"])
            policy_label = st.selectbox(
                "策略级别",
                ["硬性禁做", "条件拦截"],
                index=0 if selected_rule["policy_level"] == PolicyLevel.HARD_BLOCK.value else 1,
            )
            reason_tags = st.text_input("理由标签（逗号分隔）", value=",".join(selected_rule["reason_tags"]))
            reason_text = st.text_area("规则说明", value=selected_rule["reason_text"] or "")
            can_manual_override = st.checkbox("允许人工放行", value=selected_rule["can_manual_override"])
            priority = int(st.number_input("优先级", min_value=1, value=int(selected_rule["priority"]), step=1))
            is_active = st.checkbox("启用规则", value=selected_rule["is_active"])
            save_existing = st.form_submit_button("保存当前规则")

        if save_existing:
            with db_session() as session:
                admin_user = ensure_users(session)
                result = save_category_gate_rule(
                    session,
                    rule_id=selected_rule["id"],
                    category_name=category_name,
                    policy_level=PolicyLevel.HARD_BLOCK.value if policy_label == "硬性禁做" else PolicyLevel.SOFT_BLOCK.value,
                    reason_tags=[item.strip() for item in reason_tags.split(",") if item.strip()],
                    reason_text=reason_text,
                    can_manual_override=can_manual_override,
                    is_active=is_active,
                    priority=priority,
                    updated_by=admin_user.id,
                )
                session.commit()
            st.success(f"已更新规则：{translate_record(result)['类目名称']}")
            st.rerun()

    with st.form("create_category_gate_rule"):
        st.markdown("#### 新增不做类目")
        new_category_name = st.text_input("新增类目关键词", value="")
        new_policy_label = st.selectbox("新增策略级别", ["硬性禁做", "条件拦截"], index=0)
        new_reason_tags = st.text_input("新增理由标签（逗号分隔）", value="forbidden_category")
        new_reason_text = st.text_area("新增规则说明", value="")
        new_can_manual_override = st.checkbox("新增规则允许人工放行", value=False)
        new_priority = int(st.number_input("新增规则优先级", min_value=1, value=50, step=1))
        create_rule = st.form_submit_button("新增规则")

    if create_rule:
        if not new_category_name.strip():
            st.error("类目关键词不能为空。")
        else:
            with db_session() as session:
                admin_user = ensure_users(session)
                result = save_category_gate_rule(
                    session,
                    category_name=new_category_name,
                    policy_level=PolicyLevel.HARD_BLOCK.value if new_policy_label == "硬性禁做" else PolicyLevel.SOFT_BLOCK.value,
                    reason_tags=[item.strip() for item in new_reason_tags.split(",") if item.strip()],
                    reason_text=new_reason_text,
                    can_manual_override=new_can_manual_override,
                    is_active=True,
                    priority=new_priority,
                    updated_by=admin_user.id,
                )
                session.commit()
            st.success(f"已新增规则：{translate_record(result)['类目名称']}")
            st.rerun()

    st.markdown("#### 优先关注类目")
    if preferred_rules:
        st.dataframe(translate_dataframe(pd.DataFrame(preferred_rules)), use_container_width=True, hide_index=True)
    else:
        st.info("暂无优先关注类目。")


def _priority_filter(value: str) -> Optional[bool]:
    if value == "仅优先":
        return True
    if value == "非优先":
        return False
    return None


def _trend_conflict_filter(value: str) -> Optional[bool]:
    if value == "有冲突":
        return True
    if value == "无冲突":
        return False
    return None


def truncate_text(value: str, length: int) -> str:
    if len(value) <= length:
        return value
    return f"{value[: length - 1]}…"


def coerce_streamlit_date(value: object) -> Optional[date]:
    return value if isinstance(value, date) else None
