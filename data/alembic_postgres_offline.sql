BEGIN;

CREATE TABLE alembic_version (
    version_num VARCHAR(32) NOT NULL, 
    CONSTRAINT alembic_version_pkc PRIMARY KEY (version_num)
);

-- Running upgrade  -> 20260307_0001

CREATE TABLE users (
    id BIGSERIAL NOT NULL, 
    email VARCHAR(255) NOT NULL, 
    name VARCHAR(100) NOT NULL, 
    role VARCHAR(50) NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_users PRIMARY KEY (id), 
    CONSTRAINT uq_users_email UNIQUE (email)
);

CREATE TABLE rule_config_versions (
    id BIGSERIAL NOT NULL, 
    version_name VARCHAR(100) NOT NULL, 
    min_monthly_sales INTEGER NOT NULL, 
    min_sales_growth NUMERIC(8, 2) NOT NULL, 
    max_rating NUMERIC(4, 2) NOT NULL, 
    max_review_count INTEGER NOT NULL, 
    min_price NUMERIC(12, 2) NOT NULL, 
    min_estimated_gross_margin NUMERIC(8, 2) NOT NULL, 
    google_trends_geo VARCHAR(20) DEFAULT 'US' NOT NULL, 
    google_trends_windows JSONB DEFAULT '[]' NOT NULL, 
    daily_push_limit INTEGER DEFAULT '20' NOT NULL, 
    scan_time VARCHAR(20), 
    enabled_source_types JSONB DEFAULT '[]' NOT NULL, 
    is_active BOOLEAN DEFAULT false NOT NULL, 
    updated_by BIGINT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_rule_config_versions PRIMARY KEY (id), 
    CONSTRAINT fk_rule_config_versions_updated_by_users FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX idx_rule_config_active ON rule_config_versions (is_active);

CREATE TABLE category_gate_rules (
    id BIGSERIAL NOT NULL, 
    category_name VARCHAR(255) NOT NULL, 
    policy_level VARCHAR(30) NOT NULL, 
    reason_tags JSONB DEFAULT '[]' NOT NULL, 
    reason_text TEXT, 
    can_manual_override BOOLEAN DEFAULT false NOT NULL, 
    is_active BOOLEAN DEFAULT true NOT NULL, 
    priority INTEGER DEFAULT '100' NOT NULL, 
    created_by BIGINT, 
    updated_by BIGINT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_category_gate_rules PRIMARY KEY (id), 
    CONSTRAINT fk_category_gate_rules_created_by_users FOREIGN KEY(created_by) REFERENCES users (id) ON DELETE SET NULL, 
    CONSTRAINT fk_category_gate_rules_updated_by_users FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX idx_category_gate_category_name ON category_gate_rules (category_name);

CREATE INDEX idx_category_gate_active_level ON category_gate_rules (is_active, policy_level);

CREATE TABLE products (
    id BIGSERIAL NOT NULL, 
    asin VARCHAR(20) NOT NULL, 
    title VARCHAR(1000) NOT NULL, 
    category VARCHAR(255), 
    brand VARCHAR(255), 
    price NUMERIC(12, 2), 
    currency VARCHAR(10) DEFAULT 'USD' NOT NULL, 
    primary_keyword VARCHAR(255), 
    source_type VARCHAR(50), 
    source_value VARCHAR(255), 
    first_seen_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    last_seen_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    current_status VARCHAR(30) DEFAULT 'new' NOT NULL, 
    is_priority BOOLEAN DEFAULT false NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_products PRIMARY KEY (id), 
    CONSTRAINT uq_products_asin UNIQUE (asin)
);

CREATE INDEX idx_products_status ON products (current_status);

CREATE INDEX idx_products_category ON products (category);

CREATE INDEX idx_products_priority_status ON products (is_priority, current_status);

CREATE TABLE raw_scan_records (
    id BIGSERIAL NOT NULL, 
    source_type VARCHAR(50) NOT NULL, 
    source_value VARCHAR(255), 
    source_rank INTEGER, 
    asin VARCHAR(20) NOT NULL, 
    title VARCHAR(1000) NOT NULL, 
    category VARCHAR(255), 
    brand VARCHAR(255), 
    price NUMERIC(12, 2), 
    currency VARCHAR(10) DEFAULT 'USD' NOT NULL, 
    scanned_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    gate_status VARCHAR(30) DEFAULT 'pending' NOT NULL, 
    gate_reason_tags JSONB, 
    gate_rule_id BIGINT, 
    can_manual_override BOOLEAN DEFAULT false NOT NULL, 
    product_id BIGINT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_raw_scan_records PRIMARY KEY (id), 
    CONSTRAINT fk_raw_scan_records_gate_rule_id_category_gate_rules FOREIGN KEY(gate_rule_id) REFERENCES category_gate_rules (id) ON DELETE SET NULL, 
    CONSTRAINT fk_raw_scan_records_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL
);

CREATE INDEX idx_raw_scan_asin_scanned_at ON raw_scan_records (asin, scanned_at);

CREATE INDEX idx_raw_scan_source_type_scanned_at ON raw_scan_records (source_type, scanned_at);

CREATE INDEX idx_raw_scan_gate_status ON raw_scan_records (gate_status);

CREATE UNIQUE INDEX uq_raw_scan_source_asin_scanned ON raw_scan_records (source_type, source_value, asin, scanned_at);

CREATE TABLE product_validations (
    id BIGSERIAL NOT NULL, 
    product_id BIGINT NOT NULL, 
    validation_source VARCHAR(50) DEFAULT 'seller_sprite_web' NOT NULL, 
    monthly_sales INTEGER, 
    sales_growth NUMERIC(8, 2), 
    search_volume INTEGER, 
    search_trend VARCHAR(20), 
    rating NUMERIC(3, 2), 
    review_count INTEGER, 
    days_on_market INTEGER, 
    estimated_weight_kg NUMERIC(10, 3), 
    primary_keyword VARCHAR(255), 
    seller_sprite_1688_url TEXT, 
    validation_status VARCHAR(30) NOT NULL, 
    validation_error TEXT, 
    screenshot_path TEXT, 
    validated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_product_validations PRIMARY KEY (id), 
    CONSTRAINT fk_product_validations_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE
);

CREATE INDEX idx_product_validations_product_time ON product_validations (product_id, validated_at);

CREATE INDEX idx_product_validations_status ON product_validations (validation_status);

CREATE TABLE google_trend_validations (
    id BIGSERIAL NOT NULL, 
    product_id BIGINT NOT NULL, 
    keyword VARCHAR(255) NOT NULL, 
    geo VARCHAR(20) DEFAULT 'US' NOT NULL, 
    time_range VARCHAR(20) DEFAULT '90d_12m' NOT NULL, 
    trend_direction_90d VARCHAR(20), 
    trend_direction_12m VARCHAR(20), 
    seasonality_flag BOOLEAN DEFAULT false NOT NULL, 
    trend_status VARCHAR(30) NOT NULL, 
    trend_conflict_flag BOOLEAN DEFAULT false NOT NULL, 
    result_link TEXT, 
    screenshot_path TEXT, 
    validated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_google_trend_validations PRIMARY KEY (id), 
    CONSTRAINT fk_google_trend_validations_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE
);

CREATE INDEX idx_google_trends_product_time ON google_trend_validations (product_id, validated_at);

CREATE INDEX idx_google_trends_keyword ON google_trend_validations (keyword);

CREATE INDEX idx_google_trends_conflict ON google_trend_validations (trend_conflict_flag);

CREATE TABLE cost_parameter_versions (
    id BIGSERIAL NOT NULL, 
    effective_date DATE NOT NULL, 
    headhaul_rmb_per_kg NUMERIC(10, 2) NOT NULL, 
    usd_cny_rate NUMERIC(10, 4) NOT NULL, 
    default_referral_fee_rate NUMERIC(5, 2) NOT NULL, 
    notes TEXT, 
    is_active BOOLEAN DEFAULT false NOT NULL, 
    updated_by BIGINT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_cost_parameter_versions PRIMARY KEY (id), 
    CONSTRAINT fk_cost_parameter_versions_updated_by_users FOREIGN KEY(updated_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX idx_cost_params_active ON cost_parameter_versions (is_active);

CREATE INDEX idx_cost_params_effective_date ON cost_parameter_versions (effective_date);

CREATE TABLE amazon_fee_schedule_versions (
    id BIGSERIAL NOT NULL, 
    version_name VARCHAR(255) NOT NULL, 
    marketplace VARCHAR(50) DEFAULT 'US' NOT NULL, 
    effective_date DATE NOT NULL, 
    source_type VARCHAR(50) NOT NULL, 
    source_file_path TEXT NOT NULL, 
    is_active BOOLEAN DEFAULT false NOT NULL, 
    imported_by BIGINT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_amazon_fee_schedule_versions PRIMARY KEY (id), 
    CONSTRAINT fk_amazon_fee_schedule_versions_imported_by_users FOREIGN KEY(imported_by) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX idx_fee_schedule_active_marketplace ON amazon_fee_schedule_versions (is_active, marketplace);

CREATE TABLE amazon_fee_schedule_items (
    id BIGSERIAL NOT NULL, 
    schedule_version_id BIGINT NOT NULL, 
    size_tier VARCHAR(100) NOT NULL, 
    weight_from_kg NUMERIC(10, 3), 
    weight_to_kg NUMERIC(10, 3), 
    fee_usd NUMERIC(12, 2) NOT NULL, 
    notes TEXT, 
    CONSTRAINT pk_amazon_fee_schedule_items PRIMARY KEY (id), 
    CONSTRAINT fk_amazon_fee_schedule_items_schedule_version_id_amazon_c152 FOREIGN KEY(schedule_version_id) REFERENCES amazon_fee_schedule_versions (id) ON DELETE CASCADE
);

CREATE INDEX idx_fee_items_schedule_tier ON amazon_fee_schedule_items (schedule_version_id, size_tier);

CREATE TABLE product_cost_estimates (
    id BIGSERIAL NOT NULL, 
    product_id BIGINT NOT NULL, 
    parameter_version_id BIGINT, 
    fee_schedule_version_id BIGINT, 
    product_cost_usd NUMERIC(12, 2), 
    product_cost_source VARCHAR(50) NOT NULL, 
    headhaul_cost_usd NUMERIC(12, 2), 
    fba_fee_usd NUMERIC(12, 2), 
    referral_fee_usd NUMERIC(12, 2), 
    estimated_gross_margin NUMERIC(8, 2), 
    margin_confidence VARCHAR(20) NOT NULL, 
    is_manual_override BOOLEAN DEFAULT false NOT NULL, 
    manual_override_reason TEXT, 
    estimated_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_product_cost_estimates PRIMARY KEY (id), 
    CONSTRAINT fk_product_cost_estimates_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE, 
    CONSTRAINT fk_product_cost_estimates_parameter_version_id_cost_par_7281 FOREIGN KEY(parameter_version_id) REFERENCES cost_parameter_versions (id) ON DELETE SET NULL, 
    CONSTRAINT fk_product_cost_estimates_fee_schedule_version_id_amazo_1f57 FOREIGN KEY(fee_schedule_version_id) REFERENCES amazon_fee_schedule_versions (id) ON DELETE SET NULL
);

CREATE INDEX idx_product_cost_estimates_product_time ON product_cost_estimates (product_id, estimated_at);

CREATE INDEX idx_product_cost_estimates_manual ON product_cost_estimates (is_manual_override);

CREATE TABLE product_scores (
    id BIGSERIAL NOT NULL, 
    product_id BIGINT NOT NULL, 
    demand_score NUMERIC(8, 2) DEFAULT '0' NOT NULL, 
    competition_score NUMERIC(8, 2) DEFAULT '0' NOT NULL, 
    trend_score NUMERIC(8, 2) DEFAULT '0' NOT NULL, 
    profit_score NUMERIC(8, 2) DEFAULT '0' NOT NULL, 
    total_score NUMERIC(8, 2) DEFAULT '0' NOT NULL, 
    grade VARCHAR(10) NOT NULL, 
    score_version VARCHAR(50) NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_product_scores PRIMARY KEY (id), 
    CONSTRAINT fk_product_scores_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE
);

CREATE INDEX idx_product_scores_product_time ON product_scores (product_id, created_at);

CREATE INDEX idx_product_scores_grade_total ON product_scores (grade, total_score);

CREATE TABLE push_batches (
    id BIGSERIAL NOT NULL, 
    batch_date DATE NOT NULL, 
    channel VARCHAR(50) NOT NULL, 
    candidate_count INTEGER DEFAULT '0' NOT NULL, 
    sent_count INTEGER DEFAULT '0' NOT NULL, 
    send_status VARCHAR(30) NOT NULL, 
    snapshot_path TEXT, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_push_batches PRIMARY KEY (id)
);

CREATE INDEX idx_push_batches_date ON push_batches (batch_date);

CREATE TABLE push_batch_items (
    id BIGSERIAL NOT NULL, 
    batch_id BIGINT NOT NULL, 
    product_id BIGINT NOT NULL, 
    rank_position INTEGER NOT NULL, 
    push_reason_summary TEXT, 
    clicked_at TIMESTAMP WITH TIME ZONE, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_push_batch_items PRIMARY KEY (id), 
    CONSTRAINT fk_push_batch_items_batch_id_push_batches FOREIGN KEY(batch_id) REFERENCES push_batches (id) ON DELETE CASCADE, 
    CONSTRAINT fk_push_batch_items_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE
);

CREATE INDEX idx_push_items_batch_rank ON push_batch_items (batch_id, rank_position);

CREATE INDEX idx_push_items_product ON push_batch_items (product_id);

CREATE TABLE product_decisions (
    id BIGSERIAL NOT NULL, 
    product_id BIGINT NOT NULL, 
    decision_stage VARCHAR(50) NOT NULL, 
    decision_result VARCHAR(30) NOT NULL, 
    reason_tags JSONB DEFAULT '[]' NOT NULL, 
    reason_text TEXT, 
    operator_id BIGINT, 
    operator_name VARCHAR(100) NOT NULL, 
    decided_at TIMESTAMP WITH TIME ZONE NOT NULL, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_product_decisions PRIMARY KEY (id), 
    CONSTRAINT fk_product_decisions_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE CASCADE, 
    CONSTRAINT fk_product_decisions_operator_id_users FOREIGN KEY(operator_id) REFERENCES users (id) ON DELETE SET NULL
);

CREATE INDEX idx_product_decisions_product_time ON product_decisions (product_id, decided_at);

CREATE INDEX idx_product_decisions_result ON product_decisions (decision_result);

CREATE TABLE task_runs (
    id BIGSERIAL NOT NULL, 
    task_name VARCHAR(100) NOT NULL, 
    task_type VARCHAR(50) NOT NULL, 
    status VARCHAR(30) NOT NULL, 
    started_at TIMESTAMP WITH TIME ZONE, 
    finished_at TIMESTAMP WITH TIME ZONE, 
    total_count INTEGER DEFAULT '0' NOT NULL, 
    success_count INTEGER DEFAULT '0' NOT NULL, 
    failed_count INTEGER DEFAULT '0' NOT NULL, 
    error_summary TEXT, 
    payload JSONB, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_task_runs PRIMARY KEY (id)
);

CREATE INDEX idx_task_runs_type_created ON task_runs (task_type, created_at);

CREATE INDEX idx_task_runs_status ON task_runs (status);

CREATE TABLE task_run_items (
    id BIGSERIAL NOT NULL, 
    task_run_id BIGINT NOT NULL, 
    product_id BIGINT, 
    raw_scan_record_id BIGINT, 
    status VARCHAR(30) NOT NULL, 
    error_message TEXT, 
    meta JSONB, 
    created_at TIMESTAMP WITH TIME ZONE DEFAULT now() NOT NULL, 
    CONSTRAINT pk_task_run_items PRIMARY KEY (id), 
    CONSTRAINT fk_task_run_items_task_run_id_task_runs FOREIGN KEY(task_run_id) REFERENCES task_runs (id) ON DELETE CASCADE, 
    CONSTRAINT fk_task_run_items_product_id_products FOREIGN KEY(product_id) REFERENCES products (id) ON DELETE SET NULL, 
    CONSTRAINT fk_task_run_items_raw_scan_record_id_raw_scan_records FOREIGN KEY(raw_scan_record_id) REFERENCES raw_scan_records (id) ON DELETE SET NULL
);

CREATE INDEX idx_task_run_items_task_status ON task_run_items (task_run_id, status);

CREATE INDEX idx_task_run_items_product ON task_run_items (product_id);

INSERT INTO alembic_version (version_num) VALUES ('20260307_0001') RETURNING alembic_version.version_num;

COMMIT;

