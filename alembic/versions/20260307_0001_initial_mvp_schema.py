"""initial mvp schema

Revision ID: 20260307_0001
Revises:
Create Date: 2026-03-07 21:30:00
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


def id_type() -> sa.TypeEngine:
    return sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def json_type() -> sa.TypeEngine:
    return sa.JSON().with_variant(postgresql.JSONB(astext_type=sa.Text()), "postgresql")


# revision identifiers, used by Alembic.
revision = "20260307_0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "users",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("email", sa.String(length=255), nullable=False),
        sa.Column("name", sa.String(length=100), nullable=False),
        sa.Column("role", sa.String(length=50), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("email", name="uq_users_email"),
    )

    op.create_table(
        "rule_config_versions",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("version_name", sa.String(length=100), nullable=False),
        sa.Column("min_monthly_sales", sa.Integer(), nullable=False),
        sa.Column("min_sales_growth", sa.Numeric(8, 2), nullable=False),
        sa.Column("max_rating", sa.Numeric(4, 2), nullable=False),
        sa.Column("max_review_count", sa.Integer(), nullable=False),
        sa.Column("min_price", sa.Numeric(12, 2), nullable=False),
        sa.Column("min_estimated_gross_margin", sa.Numeric(8, 2), nullable=False),
        sa.Column("google_trends_geo", sa.String(length=20), nullable=False, server_default="US"),
        sa.Column("google_trends_windows", json_type(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("daily_push_limit", sa.Integer(), nullable=False, server_default="20"),
        sa.Column("scan_time", sa.String(length=20), nullable=True),
        sa.Column("enabled_source_types", json_type(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_rule_config_active", "rule_config_versions", ["is_active"])

    op.create_table(
        "category_gate_rules",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("category_name", sa.String(length=255), nullable=False),
        sa.Column("policy_level", sa.String(length=30), nullable=False),
        sa.Column("reason_tags", json_type(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("reason_text", sa.Text(), nullable=True),
        sa.Column("can_manual_override", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("true")),
        sa.Column("priority", sa.Integer(), nullable=False, server_default="100"),
        sa.Column("created_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("updated_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_category_gate_category_name", "category_gate_rules", ["category_name"])
    op.create_index("idx_category_gate_active_level", "category_gate_rules", ["is_active", "policy_level"])

    op.create_table(
        "products",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("asin", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=1000), nullable=False),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("brand", sa.String(length=255), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="USD"),
        sa.Column("primary_keyword", sa.String(length=255), nullable=True),
        sa.Column("source_type", sa.String(length=50), nullable=True),
        sa.Column("source_value", sa.String(length=255), nullable=True),
        sa.Column("first_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("current_status", sa.String(length=30), nullable=False, server_default="new"),
        sa.Column("is_priority", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("asin", name="uq_products_asin"),
    )
    op.create_index("idx_products_status", "products", ["current_status"])
    op.create_index("idx_products_category", "products", ["category"])
    op.create_index("idx_products_priority_status", "products", ["is_priority", "current_status"])

    op.create_table(
        "raw_scan_records",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_value", sa.String(length=255), nullable=True),
        sa.Column("source_rank", sa.Integer(), nullable=True),
        sa.Column("asin", sa.String(length=20), nullable=False),
        sa.Column("title", sa.String(length=1000), nullable=False),
        sa.Column("category", sa.String(length=255), nullable=True),
        sa.Column("brand", sa.String(length=255), nullable=True),
        sa.Column("price", sa.Numeric(12, 2), nullable=True),
        sa.Column("currency", sa.String(length=10), nullable=False, server_default="USD"),
        sa.Column("scanned_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("gate_status", sa.String(length=30), nullable=False, server_default="pending"),
        sa.Column("gate_reason_tags", json_type(), nullable=True),
        sa.Column("gate_rule_id", sa.BigInteger(), sa.ForeignKey("category_gate_rules.id", ondelete="SET NULL"), nullable=True),
        sa.Column("can_manual_override", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_raw_scan_asin_scanned_at", "raw_scan_records", ["asin", "scanned_at"])
    op.create_index("idx_raw_scan_source_type_scanned_at", "raw_scan_records", ["source_type", "scanned_at"])
    op.create_index("idx_raw_scan_gate_status", "raw_scan_records", ["gate_status"])
    op.create_index("uq_raw_scan_source_asin_scanned", "raw_scan_records", ["source_type", "source_value", "asin", "scanned_at"], unique=True)

    op.create_table(
        "product_validations",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("validation_source", sa.String(length=50), nullable=False, server_default="seller_sprite_web"),
        sa.Column("monthly_sales", sa.Integer(), nullable=True),
        sa.Column("sales_growth", sa.Numeric(8, 2), nullable=True),
        sa.Column("search_volume", sa.Integer(), nullable=True),
        sa.Column("search_trend", sa.String(length=20), nullable=True),
        sa.Column("rating", sa.Numeric(3, 2), nullable=True),
        sa.Column("review_count", sa.Integer(), nullable=True),
        sa.Column("days_on_market", sa.Integer(), nullable=True),
        sa.Column("estimated_weight_kg", sa.Numeric(10, 3), nullable=True),
        sa.Column("primary_keyword", sa.String(length=255), nullable=True),
        sa.Column("seller_sprite_1688_url", sa.Text(), nullable=True),
        sa.Column("validation_status", sa.String(length=30), nullable=False),
        sa.Column("validation_error", sa.Text(), nullable=True),
        sa.Column("screenshot_path", sa.Text(), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_product_validations_product_time", "product_validations", ["product_id", "validated_at"])
    op.create_index("idx_product_validations_status", "product_validations", ["validation_status"])

    op.create_table(
        "google_trend_validations",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("keyword", sa.String(length=255), nullable=False),
        sa.Column("geo", sa.String(length=20), nullable=False, server_default="US"),
        sa.Column("time_range", sa.String(length=20), nullable=False, server_default="90d_12m"),
        sa.Column("trend_direction_90d", sa.String(length=20), nullable=True),
        sa.Column("trend_direction_12m", sa.String(length=20), nullable=True),
        sa.Column("seasonality_flag", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("trend_status", sa.String(length=30), nullable=False),
        sa.Column("trend_conflict_flag", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("result_link", sa.Text(), nullable=True),
        sa.Column("screenshot_path", sa.Text(), nullable=True),
        sa.Column("validated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_google_trends_product_time", "google_trend_validations", ["product_id", "validated_at"])
    op.create_index("idx_google_trends_keyword", "google_trend_validations", ["keyword"])
    op.create_index("idx_google_trends_conflict", "google_trend_validations", ["trend_conflict_flag"])

    op.create_table(
        "cost_parameter_versions",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("headhaul_rmb_per_kg", sa.Numeric(10, 2), nullable=False),
        sa.Column("usd_cny_rate", sa.Numeric(10, 4), nullable=False),
        sa.Column("default_referral_fee_rate", sa.Numeric(5, 2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("updated_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_cost_params_active", "cost_parameter_versions", ["is_active"])
    op.create_index("idx_cost_params_effective_date", "cost_parameter_versions", ["effective_date"])

    op.create_table(
        "amazon_fee_schedule_versions",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("version_name", sa.String(length=255), nullable=False),
        sa.Column("marketplace", sa.String(length=50), nullable=False, server_default="US"),
        sa.Column("effective_date", sa.Date(), nullable=False),
        sa.Column("source_type", sa.String(length=50), nullable=False),
        sa.Column("source_file_path", sa.Text(), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("imported_by", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_fee_schedule_active_marketplace", "amazon_fee_schedule_versions", ["is_active", "marketplace"])

    op.create_table(
        "amazon_fee_schedule_items",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("schedule_version_id", sa.BigInteger(), sa.ForeignKey("amazon_fee_schedule_versions.id", ondelete="CASCADE"), nullable=False),
        sa.Column("size_tier", sa.String(length=100), nullable=False),
        sa.Column("weight_from_kg", sa.Numeric(10, 3), nullable=True),
        sa.Column("weight_to_kg", sa.Numeric(10, 3), nullable=True),
        sa.Column("fee_usd", sa.Numeric(12, 2), nullable=False),
        sa.Column("notes", sa.Text(), nullable=True),
    )
    op.create_index("idx_fee_items_schedule_tier", "amazon_fee_schedule_items", ["schedule_version_id", "size_tier"])

    op.create_table(
        "product_cost_estimates",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("parameter_version_id", sa.BigInteger(), sa.ForeignKey("cost_parameter_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("fee_schedule_version_id", sa.BigInteger(), sa.ForeignKey("amazon_fee_schedule_versions.id", ondelete="SET NULL"), nullable=True),
        sa.Column("product_cost_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("product_cost_source", sa.String(length=50), nullable=False),
        sa.Column("headhaul_cost_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("fba_fee_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("referral_fee_usd", sa.Numeric(12, 2), nullable=True),
        sa.Column("estimated_gross_margin", sa.Numeric(8, 2), nullable=True),
        sa.Column("margin_confidence", sa.String(length=20), nullable=False),
        sa.Column("is_manual_override", sa.Boolean(), nullable=False, server_default=sa.text("false")),
        sa.Column("manual_override_reason", sa.Text(), nullable=True),
        sa.Column("estimated_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_product_cost_estimates_product_time", "product_cost_estimates", ["product_id", "estimated_at"])
    op.create_index("idx_product_cost_estimates_manual", "product_cost_estimates", ["is_manual_override"])

    op.create_table(
        "product_scores",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("demand_score", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("competition_score", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("trend_score", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("profit_score", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("total_score", sa.Numeric(8, 2), nullable=False, server_default="0"),
        sa.Column("grade", sa.String(length=10), nullable=False),
        sa.Column("score_version", sa.String(length=50), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_product_scores_product_time", "product_scores", ["product_id", "created_at"])
    op.create_index("idx_product_scores_grade_total", "product_scores", ["grade", "total_score"])

    op.create_table(
        "push_batches",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("batch_date", sa.Date(), nullable=False),
        sa.Column("channel", sa.String(length=50), nullable=False),
        sa.Column("candidate_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sent_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("send_status", sa.String(length=30), nullable=False),
        sa.Column("snapshot_path", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_push_batches_date", "push_batches", ["batch_date"])

    op.create_table(
        "push_batch_items",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("batch_id", sa.BigInteger(), sa.ForeignKey("push_batches.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("rank_position", sa.Integer(), nullable=False),
        sa.Column("push_reason_summary", sa.Text(), nullable=True),
        sa.Column("clicked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_push_items_batch_rank", "push_batch_items", ["batch_id", "rank_position"])
    op.create_index("idx_push_items_product", "push_batch_items", ["product_id"])

    op.create_table(
        "product_decisions",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision_stage", sa.String(length=50), nullable=False),
        sa.Column("decision_result", sa.String(length=30), nullable=False),
        sa.Column("reason_tags", json_type(), nullable=False, server_default=sa.text("'[]'")),
        sa.Column("reason_text", sa.Text(), nullable=True),
        sa.Column("operator_id", sa.BigInteger(), sa.ForeignKey("users.id", ondelete="SET NULL"), nullable=True),
        sa.Column("operator_name", sa.String(length=100), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_product_decisions_product_time", "product_decisions", ["product_id", "decided_at"])
    op.create_index("idx_product_decisions_result", "product_decisions", ["decision_result"])

    op.create_table(
        "task_runs",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("task_name", sa.String(length=100), nullable=False),
        sa.Column("task_type", sa.String(length=50), nullable=False),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("finished_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("total_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("success_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("error_summary", sa.Text(), nullable=True),
        sa.Column("payload", json_type(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_task_runs_type_created", "task_runs", ["task_type", "created_at"])
    op.create_index("idx_task_runs_status", "task_runs", ["status"])

    op.create_table(
        "task_run_items",
        sa.Column("id", id_type(), primary_key=True, autoincrement=True),
        sa.Column("task_run_id", sa.BigInteger(), sa.ForeignKey("task_runs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("product_id", sa.BigInteger(), sa.ForeignKey("products.id", ondelete="SET NULL"), nullable=True),
        sa.Column("raw_scan_record_id", sa.BigInteger(), sa.ForeignKey("raw_scan_records.id", ondelete="SET NULL"), nullable=True),
        sa.Column("status", sa.String(length=30), nullable=False),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("meta", json_type(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("idx_task_run_items_task_status", "task_run_items", ["task_run_id", "status"])
    op.create_index("idx_task_run_items_product", "task_run_items", ["product_id"])


def downgrade() -> None:
    op.drop_index("idx_task_run_items_product", table_name="task_run_items")
    op.drop_index("idx_task_run_items_task_status", table_name="task_run_items")
    op.drop_table("task_run_items")

    op.drop_index("idx_task_runs_status", table_name="task_runs")
    op.drop_index("idx_task_runs_type_created", table_name="task_runs")
    op.drop_table("task_runs")

    op.drop_index("idx_product_decisions_result", table_name="product_decisions")
    op.drop_index("idx_product_decisions_product_time", table_name="product_decisions")
    op.drop_table("product_decisions")

    op.drop_index("idx_push_items_product", table_name="push_batch_items")
    op.drop_index("idx_push_items_batch_rank", table_name="push_batch_items")
    op.drop_table("push_batch_items")

    op.drop_index("idx_push_batches_date", table_name="push_batches")
    op.drop_table("push_batches")

    op.drop_index("idx_product_scores_grade_total", table_name="product_scores")
    op.drop_index("idx_product_scores_product_time", table_name="product_scores")
    op.drop_table("product_scores")

    op.drop_index("idx_product_cost_estimates_manual", table_name="product_cost_estimates")
    op.drop_index("idx_product_cost_estimates_product_time", table_name="product_cost_estimates")
    op.drop_table("product_cost_estimates")

    op.drop_index("idx_fee_items_schedule_tier", table_name="amazon_fee_schedule_items")
    op.drop_table("amazon_fee_schedule_items")

    op.drop_index("idx_fee_schedule_active_marketplace", table_name="amazon_fee_schedule_versions")
    op.drop_table("amazon_fee_schedule_versions")

    op.drop_index("idx_cost_params_effective_date", table_name="cost_parameter_versions")
    op.drop_index("idx_cost_params_active", table_name="cost_parameter_versions")
    op.drop_table("cost_parameter_versions")

    op.drop_index("idx_google_trends_conflict", table_name="google_trend_validations")
    op.drop_index("idx_google_trends_keyword", table_name="google_trend_validations")
    op.drop_index("idx_google_trends_product_time", table_name="google_trend_validations")
    op.drop_table("google_trend_validations")

    op.drop_index("idx_product_validations_status", table_name="product_validations")
    op.drop_index("idx_product_validations_product_time", table_name="product_validations")
    op.drop_table("product_validations")

    op.drop_index("uq_raw_scan_source_asin_scanned", table_name="raw_scan_records")
    op.drop_index("idx_raw_scan_gate_status", table_name="raw_scan_records")
    op.drop_index("idx_raw_scan_source_type_scanned_at", table_name="raw_scan_records")
    op.drop_index("idx_raw_scan_asin_scanned_at", table_name="raw_scan_records")
    op.drop_table("raw_scan_records")

    op.drop_index("idx_products_priority_status", table_name="products")
    op.drop_index("idx_products_category", table_name="products")
    op.drop_index("idx_products_status", table_name="products")
    op.drop_table("products")

    op.drop_index("idx_category_gate_active_level", table_name="category_gate_rules")
    op.drop_index("idx_category_gate_category_name", table_name="category_gate_rules")
    op.drop_table("category_gate_rules")

    op.drop_index("idx_rule_config_active", table_name="rule_config_versions")
    op.drop_table("rule_config_versions")

    op.drop_table("users")
