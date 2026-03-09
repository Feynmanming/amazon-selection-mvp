BEGIN;

CREATE TABLE IF NOT EXISTS users (
    id BIGSERIAL PRIMARY KEY,
    email VARCHAR(255) NOT NULL UNIQUE,
    name VARCHAR(100) NOT NULL,
    role VARCHAR(50) NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS rule_config_versions (
    id BIGSERIAL PRIMARY KEY,
    version_name VARCHAR(100) NOT NULL,
    min_monthly_sales INT NOT NULL,
    min_sales_growth NUMERIC(8, 2) NOT NULL,
    max_rating NUMERIC(4, 2) NOT NULL,
    max_review_count INT NOT NULL,
    min_price NUMERIC(12, 2) NOT NULL,
    min_estimated_gross_margin NUMERIC(8, 2) NOT NULL,
    google_trends_geo VARCHAR(20) NOT NULL DEFAULT 'US',
    google_trends_windows JSONB NOT NULL DEFAULT '[]'::jsonb,
    daily_push_limit INT NOT NULL DEFAULT 20,
    scan_time VARCHAR(20),
    enabled_source_types JSONB NOT NULL DEFAULT '[]'::jsonb,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    updated_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_rule_config_active ON rule_config_versions (is_active);

CREATE TABLE IF NOT EXISTS category_gate_rules (
    id BIGSERIAL PRIMARY KEY,
    category_name VARCHAR(255) NOT NULL,
    policy_level VARCHAR(30) NOT NULL,
    reason_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    reason_text TEXT,
    can_manual_override BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    priority INT NOT NULL DEFAULT 100,
    created_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    updated_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_category_gate_category_name ON category_gate_rules (category_name);
CREATE INDEX IF NOT EXISTS idx_category_gate_active_level ON category_gate_rules (is_active, policy_level);

CREATE TABLE IF NOT EXISTS products (
    id BIGSERIAL PRIMARY KEY,
    asin VARCHAR(20) NOT NULL UNIQUE,
    title VARCHAR(1000) NOT NULL,
    category VARCHAR(255),
    brand VARCHAR(255),
    price NUMERIC(12, 2),
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    primary_keyword VARCHAR(255),
    source_type VARCHAR(50),
    source_value VARCHAR(255),
    first_seen_at TIMESTAMPTZ NOT NULL,
    last_seen_at TIMESTAMPTZ NOT NULL,
    current_status VARCHAR(30) NOT NULL DEFAULT 'new',
    is_priority BOOLEAN NOT NULL DEFAULT FALSE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_products_status ON products (current_status);
CREATE INDEX IF NOT EXISTS idx_products_category ON products (category);
CREATE INDEX IF NOT EXISTS idx_products_priority_status ON products (is_priority, current_status);

CREATE TABLE IF NOT EXISTS raw_scan_records (
    id BIGSERIAL PRIMARY KEY,
    source_type VARCHAR(50) NOT NULL,
    source_value VARCHAR(255),
    source_rank INT,
    asin VARCHAR(20) NOT NULL,
    title VARCHAR(1000) NOT NULL,
    category VARCHAR(255),
    brand VARCHAR(255),
    price NUMERIC(12, 2),
    currency VARCHAR(10) NOT NULL DEFAULT 'USD',
    scanned_at TIMESTAMPTZ NOT NULL,
    gate_status VARCHAR(30) NOT NULL DEFAULT 'pending',
    gate_reason_tags JSONB,
    gate_rule_id BIGINT REFERENCES category_gate_rules(id) ON DELETE SET NULL,
    can_manual_override BOOLEAN NOT NULL DEFAULT FALSE,
    product_id BIGINT REFERENCES products(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE UNIQUE INDEX IF NOT EXISTS uq_raw_scan_source_asin_scanned
    ON raw_scan_records (source_type, source_value, asin, scanned_at);
CREATE INDEX IF NOT EXISTS idx_raw_scan_asin_scanned_at ON raw_scan_records (asin, scanned_at DESC);
CREATE INDEX IF NOT EXISTS idx_raw_scan_source_type_scanned_at ON raw_scan_records (source_type, scanned_at DESC);
CREATE INDEX IF NOT EXISTS idx_raw_scan_gate_status ON raw_scan_records (gate_status);

CREATE TABLE IF NOT EXISTS product_validations (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    validation_source VARCHAR(50) NOT NULL DEFAULT 'seller_sprite_web',
    monthly_sales INT,
    sales_growth NUMERIC(8, 2),
    search_volume INT,
    search_trend VARCHAR(20),
    rating NUMERIC(3, 2),
    review_count INT,
    days_on_market INT,
    estimated_weight_kg NUMERIC(10, 3),
    primary_keyword VARCHAR(255),
    seller_sprite_1688_url TEXT,
    validation_status VARCHAR(30) NOT NULL,
    validation_error TEXT,
    screenshot_path TEXT,
    validated_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_product_validations_product_time
    ON product_validations (product_id, validated_at DESC);
CREATE INDEX IF NOT EXISTS idx_product_validations_status
    ON product_validations (validation_status);

CREATE TABLE IF NOT EXISTS google_trend_validations (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    keyword VARCHAR(255) NOT NULL,
    geo VARCHAR(20) NOT NULL DEFAULT 'US',
    time_range VARCHAR(20) NOT NULL DEFAULT '90d_12m',
    trend_direction_90d VARCHAR(20),
    trend_direction_12m VARCHAR(20),
    seasonality_flag BOOLEAN NOT NULL DEFAULT FALSE,
    trend_status VARCHAR(30) NOT NULL,
    trend_conflict_flag BOOLEAN NOT NULL DEFAULT FALSE,
    result_link TEXT,
    screenshot_path TEXT,
    validated_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_google_trends_product_time
    ON google_trend_validations (product_id, validated_at DESC);
CREATE INDEX IF NOT EXISTS idx_google_trends_keyword
    ON google_trend_validations (keyword);
CREATE INDEX IF NOT EXISTS idx_google_trends_conflict
    ON google_trend_validations (trend_conflict_flag);

CREATE TABLE IF NOT EXISTS cost_parameter_versions (
    id BIGSERIAL PRIMARY KEY,
    effective_date DATE NOT NULL,
    headhaul_rmb_per_kg NUMERIC(10, 2) NOT NULL,
    usd_cny_rate NUMERIC(10, 4) NOT NULL,
    default_referral_fee_rate NUMERIC(5, 2) NOT NULL,
    notes TEXT,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    updated_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_cost_params_active ON cost_parameter_versions (is_active);
CREATE INDEX IF NOT EXISTS idx_cost_params_effective_date ON cost_parameter_versions (effective_date DESC);

CREATE TABLE IF NOT EXISTS amazon_fee_schedule_versions (
    id BIGSERIAL PRIMARY KEY,
    version_name VARCHAR(255) NOT NULL,
    marketplace VARCHAR(50) NOT NULL DEFAULT 'US',
    effective_date DATE NOT NULL,
    source_type VARCHAR(50) NOT NULL,
    source_file_path TEXT NOT NULL,
    is_active BOOLEAN NOT NULL DEFAULT FALSE,
    imported_by BIGINT REFERENCES users(id) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_fee_schedule_active_marketplace
    ON amazon_fee_schedule_versions (is_active, marketplace);

CREATE TABLE IF NOT EXISTS amazon_fee_schedule_items (
    id BIGSERIAL PRIMARY KEY,
    schedule_version_id BIGINT NOT NULL REFERENCES amazon_fee_schedule_versions(id) ON DELETE CASCADE,
    size_tier VARCHAR(100) NOT NULL,
    weight_from_kg NUMERIC(10, 3),
    weight_to_kg NUMERIC(10, 3),
    fee_usd NUMERIC(12, 2) NOT NULL,
    notes TEXT
);

CREATE INDEX IF NOT EXISTS idx_fee_items_schedule_tier
    ON amazon_fee_schedule_items (schedule_version_id, size_tier);

CREATE TABLE IF NOT EXISTS product_cost_estimates (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    parameter_version_id BIGINT REFERENCES cost_parameter_versions(id) ON DELETE SET NULL,
    fee_schedule_version_id BIGINT REFERENCES amazon_fee_schedule_versions(id) ON DELETE SET NULL,
    product_cost_usd NUMERIC(12, 2),
    product_cost_source VARCHAR(50) NOT NULL,
    headhaul_cost_usd NUMERIC(12, 2),
    fba_fee_usd NUMERIC(12, 2),
    referral_fee_usd NUMERIC(12, 2),
    estimated_gross_margin NUMERIC(8, 2),
    margin_confidence VARCHAR(20) NOT NULL,
    is_manual_override BOOLEAN NOT NULL DEFAULT FALSE,
    manual_override_reason TEXT,
    estimated_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_product_cost_estimates_product_time
    ON product_cost_estimates (product_id, estimated_at DESC);
CREATE INDEX IF NOT EXISTS idx_product_cost_estimates_manual
    ON product_cost_estimates (is_manual_override);

CREATE TABLE IF NOT EXISTS product_scores (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    demand_score NUMERIC(8, 2) NOT NULL DEFAULT 0,
    competition_score NUMERIC(8, 2) NOT NULL DEFAULT 0,
    trend_score NUMERIC(8, 2) NOT NULL DEFAULT 0,
    profit_score NUMERIC(8, 2) NOT NULL DEFAULT 0,
    total_score NUMERIC(8, 2) NOT NULL DEFAULT 0,
    grade VARCHAR(10) NOT NULL,
    score_version VARCHAR(50) NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_product_scores_product_time
    ON product_scores (product_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_product_scores_grade_total
    ON product_scores (grade, total_score DESC);

CREATE TABLE IF NOT EXISTS push_batches (
    id BIGSERIAL PRIMARY KEY,
    batch_date DATE NOT NULL,
    channel VARCHAR(50) NOT NULL,
    candidate_count INT NOT NULL DEFAULT 0,
    sent_count INT NOT NULL DEFAULT 0,
    send_status VARCHAR(30) NOT NULL,
    snapshot_path TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_push_batches_date ON push_batches (batch_date DESC);

CREATE TABLE IF NOT EXISTS push_batch_items (
    id BIGSERIAL PRIMARY KEY,
    batch_id BIGINT NOT NULL REFERENCES push_batches(id) ON DELETE CASCADE,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    rank_position INT NOT NULL,
    push_reason_summary TEXT,
    clicked_at TIMESTAMPTZ,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_push_items_batch_rank ON push_batch_items (batch_id, rank_position);
CREATE INDEX IF NOT EXISTS idx_push_items_product ON push_batch_items (product_id);

CREATE TABLE IF NOT EXISTS product_decisions (
    id BIGSERIAL PRIMARY KEY,
    product_id BIGINT NOT NULL REFERENCES products(id) ON DELETE CASCADE,
    decision_stage VARCHAR(50) NOT NULL,
    decision_result VARCHAR(30) NOT NULL,
    reason_tags JSONB NOT NULL DEFAULT '[]'::jsonb,
    reason_text TEXT,
    operator_id BIGINT REFERENCES users(id) ON DELETE SET NULL,
    operator_name VARCHAR(100) NOT NULL,
    decided_at TIMESTAMPTZ NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_product_decisions_product_time
    ON product_decisions (product_id, decided_at DESC);
CREATE INDEX IF NOT EXISTS idx_product_decisions_result
    ON product_decisions (decision_result);

CREATE TABLE IF NOT EXISTS task_runs (
    id BIGSERIAL PRIMARY KEY,
    task_name VARCHAR(100) NOT NULL,
    task_type VARCHAR(50) NOT NULL,
    status VARCHAR(30) NOT NULL,
    started_at TIMESTAMPTZ,
    finished_at TIMESTAMPTZ,
    total_count INT NOT NULL DEFAULT 0,
    success_count INT NOT NULL DEFAULT 0,
    failed_count INT NOT NULL DEFAULT 0,
    error_summary TEXT,
    payload JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_task_runs_type_created
    ON task_runs (task_type, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_task_runs_status
    ON task_runs (status);

CREATE TABLE IF NOT EXISTS task_run_items (
    id BIGSERIAL PRIMARY KEY,
    task_run_id BIGINT NOT NULL REFERENCES task_runs(id) ON DELETE CASCADE,
    product_id BIGINT REFERENCES products(id) ON DELETE SET NULL,
    raw_scan_record_id BIGINT REFERENCES raw_scan_records(id) ON DELETE SET NULL,
    status VARCHAR(30) NOT NULL,
    error_message TEXT,
    meta JSONB,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_task_run_items_task_status
    ON task_run_items (task_run_id, status);
CREATE INDEX IF NOT EXISTS idx_task_run_items_product
    ON task_run_items (product_id);

COMMIT;
