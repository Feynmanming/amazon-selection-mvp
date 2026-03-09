from __future__ import annotations

import pandas as pd
import plotly.express as px
import streamlit as st

from src.constants import Thresholds
from src.engine import (
    build_summary_cards,
    compliance_scan,
    normalize_columns,
    preprocess,
    run_s0_filter,
    s2_market_concentration,
    s3_finance,
    s3_radar_scores,
)
from src.reporting import to_excel_bytes, to_html_report
from src.ui import render_admin_console
from src.ui.i18n import translate_dataframe


st.set_page_config(page_title="海外选品自动化分析系统 MVP", layout="wide")
st.title("海外选品自动化分析系统")
st.caption("包含两套工作台：MVP 管理台 + 传统上传分析台")


PRESETS = {
    "PRD默认(严格)": Thresholds(),
    "宠物类实战": Thresholds(
        min_monthly_sales=300,
        min_sales_growth=5.0,
        max_rating=4.7,
        min_price=20.0,
        max_review_count=10_000,
        min_gross_margin=40.0,
        min_category_revenue=500_000.0,
        return_reserve_pct=5.0,
        seeding_pct=5.0,
        ad_pct=5.0,
        fx_loss_pct=2.0,
        platform_fee_pct=15.0,
        default_order_qty=500,
        roi_pass_pct=15.0,
    ),
}


def _apply_preset_to_state(preset: Thresholds) -> None:
    st.session_state["min_monthly_sales"] = int(preset.min_monthly_sales)
    st.session_state["min_sales_growth"] = float(preset.min_sales_growth)
    st.session_state["max_rating"] = float(preset.max_rating)
    st.session_state["min_price"] = float(preset.min_price)
    st.session_state["max_review_count"] = int(preset.max_review_count)
    st.session_state["min_gross_margin"] = float(preset.min_gross_margin)
    st.session_state["min_category_revenue"] = float(preset.min_category_revenue)
    st.session_state["return_reserve_pct"] = float(preset.return_reserve_pct)
    st.session_state["seeding_pct"] = float(preset.seeding_pct)
    st.session_state["ad_pct"] = float(preset.ad_pct)
    st.session_state["fx_loss_pct"] = float(preset.fx_loss_pct)
    st.session_state["platform_fee_pct"] = float(preset.platform_fee_pct)
    st.session_state["default_order_qty"] = int(preset.default_order_qty)
    st.session_state["roi_pass_pct"] = float(preset.roi_pass_pct)


def sidebar_thresholds() -> Thresholds:
    st.sidebar.header("阈值配置")
    preset_name = st.sidebar.selectbox("阈值预设", list(PRESETS.keys()), index=0)
    if st.session_state.get("applied_preset_name") != preset_name:
        _apply_preset_to_state(PRESETS[preset_name])
        st.session_state["applied_preset_name"] = preset_name

    return Thresholds(
        min_monthly_sales=st.sidebar.number_input("S0 月销量 >", 0, 100000, key="min_monthly_sales"),
        min_sales_growth=st.sidebar.number_input("S0 月销量增长率(%) >", 0.0, 500.0, key="min_sales_growth"),
        max_rating=st.sidebar.number_input("S0 评分 <", 0.0, 5.0, key="max_rating"),
        min_price=st.sidebar.number_input("S0 价格($) >", 0.0, 10000.0, key="min_price"),
        max_review_count=st.sidebar.number_input("S0 评论数 <", 0, 1000000, key="max_review_count"),
        min_gross_margin=st.sidebar.number_input("S0 毛利率(%) >", 0.0, 100.0, key="min_gross_margin"),
        min_category_revenue=st.sidebar.number_input("类目月销售额总量($) >", 0.0, 500000000.0, key="min_category_revenue"),
        return_reserve_pct=st.sidebar.number_input("S3 退货预留(%)", 0.0, 50.0, key="return_reserve_pct"),
        seeding_pct=st.sidebar.number_input("S3 刷单预留(%)", 0.0, 50.0, key="seeding_pct"),
        ad_pct=st.sidebar.number_input("S3 广告预留(%)", 0.0, 50.0, key="ad_pct"),
        fx_loss_pct=st.sidebar.number_input("S3 汇损(%)", 0.0, 20.0, key="fx_loss_pct"),
        platform_fee_pct=st.sidebar.number_input("S3 平台费(%)", 0.0, 30.0, key="platform_fee_pct"),
        default_order_qty=st.sidebar.number_input("首批订货量(件)", 0, 20000, key="default_order_qty"),
        roi_pass_pct=st.sidebar.number_input("ROI 通过线(%)", 0.0, 200.0, key="roi_pass_pct"),
    )


def render_upload_console() -> None:
    st.subheader("传统上传分析台")
    st.caption("保留原始的一期数据分析能力：S0 / S2 / S3 / 合规 / 投决卡导出")

    thresholds = sidebar_thresholds()
    upload = st.file_uploader("上传卖家精灵 Excel / CSV", type=["xlsx", "xls", "csv"])

    if not upload:
        st.info("请先上传数据文件。")
        return

    if upload.name.endswith(".csv"):
        raw_df = pd.read_csv(upload)
    else:
        raw_df = pd.read_excel(upload)

    norm_df, col_map = normalize_columns(raw_df)
    norm_df = preprocess(norm_df)

    if norm_df.empty:
        st.error("未识别到可用字段，请检查列名。")
        return

    with st.expander("字段映射结果", expanded=False):
        mapping_df = pd.DataFrame(
            [{"标准字段": key, "原始字段": value} for key, value in col_map.items()]
        )
        st.dataframe(mapping_df, use_container_width=True, hide_index=True)
        st.dataframe(translate_dataframe(norm_df.head(20)), use_container_width=True, hide_index=True)

    passed_s0, rejected_s0 = run_s0_filter(norm_df, thresholds)
    cards = build_summary_cards(total=len(norm_df), passed=len(passed_s0))

    s2_df = s2_market_concentration(passed_s0)
    s3_df = s3_finance(passed_s0, thresholds)
    s3_df = s3_radar_scores(s3_df)
    comp_df = compliance_scan(s3_df)

    final_candidates = comp_df[
        comp_df.get("finance_pass", False) & comp_df.get("roi_pass", False) & comp_df.get("compliance_pass", False)
    ].copy()
    final_candidates["decision"] = "🟢 强烈推荐"

    tabs = st.tabs(["S0 信号池", "S2 竞争分析", "S3 财务与六维", "合规审查", "投决卡导出"])

    with tabs[0]:
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("上传总数", int(cards["上传总数"]))
        c2.metric("通过数", int(cards["通过数"]))
        c3.metric("淘汰数", int(cards["淘汰数"]))
        c4.metric("通过率", f"{cards['通过率']}%")

        st.subheader("✅ 通过列表")
        st.dataframe(translate_dataframe(passed_s0), use_container_width=True)
        st.subheader("❌ 淘汰列表")
        st.dataframe(translate_dataframe(rejected_s0), use_container_width=True)

    with tabs[1]:
        st.subheader("市场集中度")
        if s2_df.empty:
            st.warning("缺少 category/monthly_sales/brand/buybox_type 列，无法计算 S2。")
        else:
            translated_s2 = translate_dataframe(s2_df)
            st.dataframe(translated_s2, use_container_width=True)
            fig = px.scatter(
                translated_s2,
                x="CR10",
                y="品牌前5占比",
                size="亚马逊自营占比",
                hover_name="类目",
                title="CR10 vs 品牌集中度（气泡=AMZ占比）",
            )
            st.plotly_chart(fig, use_container_width=True)

    with tabs[2]:
        st.subheader("利润测算")
        if s3_df.empty:
            st.warning("缺少 price 列，无法计算 S3。")
        else:
            show_cols = [
                c
                for c in [
                    "asin",
                    "title",
                    "price",
                    "gross_profit",
                    "gross_margin_calc",
                    "roi",
                    "finance_pass",
                    "roi_pass",
                ]
                if c in s3_df.columns
            ]
            st.dataframe(translate_dataframe(s3_df[show_cols]), use_container_width=True)

            if not s3_df.empty:
                sample = s3_df.iloc[0]
                wf_cols = [
                    "tdc_cost",
                    "headhaul",
                    "fba_fee",
                    "platform_fee",
                    "return_reserve",
                    "seeding",
                    "ad_cost",
                    "fx_loss",
                ]
                wf_data = pd.DataFrame(
                    {
                        "item": wf_cols + ["gross_profit"],
                        "value": [sample.get(c, 0) for c in wf_cols] + [sample.get("gross_profit", 0)],
                    }
                )
                wf_data = wf_data.rename(columns={"item": "项目", "value": "金额"}).replace(
                    {
                        "项目": {
                            "tdc_cost": "商品成本",
                            "headhaul": "头程费用",
                            "fba_fee": "FBA费用",
                            "platform_fee": "平台费用",
                            "return_reserve": "退货预留",
                            "seeding": "测评预留",
                            "ad_cost": "广告成本",
                            "fx_loss": "汇损",
                            "gross_profit": "毛利",
                        }
                    }
                )
                st.caption("利润瀑布近似图（展示首条样本）")
                st.plotly_chart(
                    px.bar(wf_data, x="项目", y="金额", title="成本与毛利结构"),
                    use_container_width=True,
                )

            score_cols = [
                "kw_cluster_score",
                "search_trend_score",
                "product_concentration_score",
                "sales_stability_score",
                "brand_concentration_score",
                "seller_type_score",
            ]
            score_cols = [c for c in score_cols if c in s3_df.columns]
            if score_cols:
                avg_scores = s3_df[score_cols].mean().reset_index()
                avg_scores.columns = ["dimension", "score"]
                avg_scores = avg_scores.replace(
                    {
                        "dimension": {
                            "kw_cluster_score": "关键词聚类分",
                            "search_trend_score": "搜索趋势分",
                            "product_concentration_score": "商品集中度分",
                            "sales_stability_score": "销量稳定性分",
                            "brand_concentration_score": "品牌集中度分",
                            "seller_type_score": "卖家类型分",
                        }
                    }
                )
                radar = px.line_polar(
                    avg_scores,
                    r="score",
                    theta="dimension",
                    line_close=True,
                    title="市场六维雷达图（均值）",
                )
                st.plotly_chart(radar, use_container_width=True)

    with tabs[3]:
        st.subheader("三层 Gate（一期为半自动）")
        show_cols = [
            c
            for c in [
                "asin",
                "title",
                "category_gate",
                "required_certs",
                "copy_gate_tips",
                "patent_tips",
                "compliance_pass",
            ]
            if c in comp_df.columns
        ]
        st.dataframe(translate_dataframe(comp_df[show_cols]), use_container_width=True)

    with tabs[4]:
        st.subheader("投决卡")
        st.write("规则：S0通过 + 毛利率>40% + ROI>15% + 合规通过")
        st.dataframe(translate_dataframe(final_candidates), use_container_width=True)

        report_sheets = {
            "S0通过": passed_s0,
            "S0淘汰": rejected_s0,
            "S2集中度": s2_df,
            "S3财务": s3_df,
            "合规": comp_df,
            "投决建议": final_candidates,
        }
        excel_bytes = to_excel_bytes(report_sheets)
        html_report = to_html_report(cards, final_candidates)

        st.download_button("下载 Excel 报告", data=excel_bytes, file_name="投决卡报告.xlsx")
        st.download_button("下载 HTML 投决卡", data=html_report, file_name="投决卡报告.html")


def main() -> None:
    st.sidebar.header("工作台")
    workspace = st.sidebar.radio("选择页面", ["MVP 管理台", "传统上传分析台"], index=0)

    if workspace == "MVP 管理台":
        render_admin_console()
    else:
        render_upload_console()


if __name__ == "__main__":
    main()
