# 美区 Amazon 选品系统 MVP 技术设计 V1

## 1. 目标

本文档用于承接 [amazon-selection-mvp-prd-v1.md](/Users/feynman/Documents/codex/docs/amazon-selection-mvp-prd-v1.md)，把 MVP 从产品需求推进到研发可执行层。

文档聚焦：

- MVP 推荐技术架构
- 数据库详细设计
- 后端任务流和状态机
- API 请求与响应结构
- 前端页面与 API 的映射关系

当前已落地文件：

- ORM 模型：[src/db/models.py](/Users/feynman/Documents/codex/src/db/models.py)
- Base 定义：[src/db/base.py](/Users/feynman/Documents/codex/src/db/base.py)
- 枚举定义：[src/db/enums.py](/Users/feynman/Documents/codex/src/db/enums.py)
- Session 工厂：[src/db/session.py](/Users/feynman/Documents/codex/src/db/session.py)
- PostgreSQL DDL：[sql/schema_postgres.sql](/Users/feynman/Documents/codex/sql/schema_postgres.sql)
- 查询层：[src/db/queries.py](/Users/feynman/Documents/codex/src/db/queries.py)
- FastAPI 应用：[src/api/app.py](/Users/feynman/Documents/codex/src/api/app.py)
- 路由层：[src/api/routes/health.py](/Users/feynman/Documents/codex/src/api/routes/health.py)、[src/api/routes/products.py](/Users/feynman/Documents/codex/src/api/routes/products.py)
- Schema 定义：[src/api/schemas.py](/Users/feynman/Documents/codex/src/api/schemas.py)

## 2. 与当前仓库的关系

当前仓库现状更接近：

- `Streamlit` 内部分析原型
- 单机导入表格后做规则分析
- 尚未形成“扫描 -> 验证 -> 推送 -> 留痕”的服务化闭环

建议路线：

- 当前 `Streamlit` 代码继续保留，作为算法验证和字段映射原型
- MVP 产品版新增服务化后端、定时任务和数据库
- 前端可选两条路：
  - 路线 A：继续用 `Streamlit` 做内部运营台，最快上线
  - 路线 B：用 `React/Next.js` 做独立后台，后端提供 API

推荐：

- `P1 MVP` 先允许使用 `Streamlit 或简单 Web 后台`
- 数据与任务能力必须后端服务化，避免业务逻辑写死在前端

## 3. 推荐 MVP 架构

## 3.1 组件拆分

建议 MVP 采用单仓单体服务 + Worker 的方式：

- `Frontend`
  - 内部运营工作台
  - 负责展示候选品、详情、推送记录、配置页、决策页
- `Backend API`
  - 提供商品、任务、配置、决策、推送相关接口
- `Scheduler / Worker`
  - 负责定时扫描、RPA 验证、Google Trends 验证、评分、推送
- `PostgreSQL`
  - 存储业务数据、任务记录、配置与决策记录
- `Object Storage / Local Storage`
  - 存储截图、导入文件、推送快照

## 3.2 推荐技术选型

如果按当前仓库技术栈演进，建议：

- `Frontend`
  - MVP 快速版：`Streamlit`
  - MVP 标准版：`Next.js + React`
- `Backend`
  - `FastAPI`
- `Task Runner`
  - `APScheduler + 后台任务表`
  - 若后续吞吐增加，再升级到 `Celery / RQ`
- `RPA`
  - `Playwright`
- `Database`
  - `PostgreSQL`
- `File Storage`
  - 本地目录或 S3 兼容对象存储

说明：

- 如果目标是 2-4 周尽快上线，前端继续用 `Streamlit` 更省时间
- 如果目标是多人协作、权限和操作链路更稳定，建议直接做 `Next.js + FastAPI`

## 3.3 系统主链路

```text
ScanJob
  -> RawScanRecord
  -> CategoryGate
  -> Product Upsert
  -> SellerSpriteValidation
  -> GoogleTrendValidation
  -> CostEstimate
  -> Scoring
  -> PushBatch
  -> ManualDecision
```

## 4. 数据库设计

## 4.1 设计原则

- 主业务表使用 `bigserial` 或 `uuid`
- 金额字段统一用 `numeric(12,2)` 或更高精度
- 比例字段统一按百分比保存，避免 0.15 / 15 混用
- 可扩展字段使用 `jsonb`
- 所有业务主表保留 `created_at`、`updated_at`
- 所有可配置规则使用“版本化”或“启停态”方式，不直接覆盖历史

## 4.2 枚举定义

### `source_type`

- `amazon_new_releases`
- `seller_sprite_growth_rank`
- `category_scan`
- `keyword_scan`

### `gate_status`

- `pending`
- `blocked`
- `passed`
- `manual_passed`

### `policy_level`

- `hard_block`
- `soft_block`
- `preferred`

### `validation_status`

- `pending`
- `running`
- `success`
- `failed`
- `manual_override`

### `trend_direction`

- `up`
- `flat`
- `down`
- `unknown`

### `product_status`

- `new`
- `verifying`
- `verified`
- `ranked`
- `pushed`
- `manual_review`
- `rejected`
- `watchlist`
- `next_round`
- `recommended`

### `decision_result`

- `reject`
- `watch`
- `next_round`
- `recommend`

### `margin_confidence`

- `high`
- `medium`
- `low`

### `send_status`

- `pending`
- `success`
- `failed`

## 4.3 表结构

## 4.3.1 `users`

用途：记录系统操作人。MVP 可先做内部账号表，后续可替换为飞书 SSO。

字段：

- `id bigint pk`
- `email varchar(255) unique not null`
- `name varchar(100) not null`
- `role varchar(50) not null`
- `is_active boolean not null default true`
- `created_at timestamptz not null`
- `updated_at timestamptz not null`

索引：

- `uniq_users_email (email)`

## 4.3.2 `raw_scan_records`

用途：保存所有扫描到的原始商品记录，哪怕被 Gate 拦截也保留。

字段：

- `id bigint pk`
- `source_type varchar(50) not null`
- `source_value varchar(255) null`
- `source_rank int null`
- `asin varchar(20) not null`
- `title varchar(1000) not null`
- `category varchar(255) null`
- `brand varchar(255) null`
- `price numeric(12,2) null`
- `currency varchar(10) not null default 'USD'`
- `scanned_at timestamptz not null`
- `gate_status varchar(30) not null default 'pending'`
- `gate_reason_tags jsonb null`
- `gate_rule_id bigint null`
- `can_manual_override boolean not null default false`
- `product_id bigint null`
- `created_at timestamptz not null`
- `updated_at timestamptz not null`

索引：

- `idx_raw_scan_asin_scanned_at (asin, scanned_at desc)`
- `idx_raw_scan_source_type_scanned_at (source_type, scanned_at desc)`
- `idx_raw_scan_gate_status (gate_status)`

约束：

- 同一次扫描任务内，同一 `asin + source_type + source_value` 可唯一

## 4.3.3 `category_gate_rules`

用途：类目准入规则。

字段：

- `id bigint pk`
- `category_name varchar(255) not null`
- `policy_level varchar(30) not null`
- `reason_tags jsonb not null`
- `reason_text text null`
- `can_manual_override boolean not null default false`
- `is_active boolean not null default true`
- `priority int not null default 100`
- `created_by bigint null`
- `updated_by bigint null`
- `created_at timestamptz not null`
- `updated_at timestamptz not null`

索引：

- `idx_category_gate_category_name (category_name)`
- `idx_category_gate_active_level (is_active, policy_level)`

## 4.3.4 `products`

用途：候选商品主表，按 `asin` 聚合业务状态。

字段：

- `id bigint pk`
- `asin varchar(20) not null unique`
- `title varchar(1000) not null`
- `category varchar(255) null`
- `brand varchar(255) null`
- `price numeric(12,2) null`
- `currency varchar(10) not null default 'USD'`
- `primary_keyword varchar(255) null`
- `source_type varchar(50) null`
- `source_value varchar(255) null`
- `first_seen_at timestamptz not null`
- `last_seen_at timestamptz not null`
- `current_status varchar(30) not null default 'new'`
- `is_priority boolean not null default false`
- `created_at timestamptz not null`
- `updated_at timestamptz not null`

索引：

- `uniq_products_asin (asin)`
- `idx_products_status (current_status)`
- `idx_products_category (category)`
- `idx_products_priority_status (is_priority, current_status)`

## 4.3.5 `product_validations`

用途：卖家精灵验证结果快照表。

字段：

- `id bigint pk`
- `product_id bigint not null`
- `validation_source varchar(50) not null default 'seller_sprite_web'`
- `monthly_sales int null`
- `sales_growth numeric(8,2) null`
- `search_volume int null`
- `search_trend varchar(20) null`
- `rating numeric(3,2) null`
- `review_count int null`
- `days_on_market int null`
- `estimated_weight_kg numeric(10,3) null`
- `primary_keyword varchar(255) null`
- `seller_sprite_1688_url text null`
- `validation_status varchar(30) not null`
- `validation_error text null`
- `screenshot_path text null`
- `validated_at timestamptz not null`
- `created_at timestamptz not null`

索引：

- `idx_product_validations_product_time (product_id, validated_at desc)`
- `idx_product_validations_status (validation_status)`

## 4.3.6 `google_trend_validations`

用途：Google Trends 验证结果快照表。

字段：

- `id bigint pk`
- `product_id bigint not null`
- `keyword varchar(255) not null`
- `geo varchar(20) not null default 'US'`
- `time_range varchar(20) not null default '90d_12m'`
- `trend_direction_90d varchar(20) null`
- `trend_direction_12m varchar(20) null`
- `seasonality_flag boolean not null default false`
- `trend_status varchar(30) not null`
- `trend_conflict_flag boolean not null default false`
- `result_link text null`
- `screenshot_path text null`
- `validated_at timestamptz not null`
- `created_at timestamptz not null`

索引：

- `idx_google_trends_product_time (product_id, validated_at desc)`
- `idx_google_trends_keyword (keyword)`
- `idx_google_trends_conflict (trend_conflict_flag)`

## 4.3.7 `cost_parameter_versions`

用途：头程、汇率、默认佣金等人工维护参数。

字段：

- `id bigint pk`
- `effective_date date not null`
- `headhaul_rmb_per_kg numeric(10,2) not null`
- `usd_cny_rate numeric(10,4) not null`
- `default_referral_fee_rate numeric(5,2) not null`
- `notes text null`
- `is_active boolean not null default false`
- `updated_by bigint null`
- `created_at timestamptz not null`
- `updated_at timestamptz not null`

索引：

- `idx_cost_params_active (is_active)`
- `idx_cost_params_effective_date (effective_date desc)`

## 4.3.8 `amazon_fee_schedule_versions`

用途：Amazon FBA 官方费用文件版本管理。

字段：

- `id bigint pk`
- `version_name varchar(255) not null`
- `marketplace varchar(50) not null default 'US'`
- `effective_date date not null`
- `source_type varchar(50) not null`
- `source_file_path text not null`
- `is_active boolean not null default false`
- `imported_by bigint null`
- `created_at timestamptz not null`
- `updated_at timestamptz not null`

索引：

- `idx_fee_schedule_active_marketplace (is_active, marketplace)`

## 4.3.9 `amazon_fee_schedule_items`

用途：FBA 费用文件解析后的明细。

字段：

- `id bigint pk`
- `schedule_version_id bigint not null`
- `size_tier varchar(100) not null`
- `weight_from_kg numeric(10,3) null`
- `weight_to_kg numeric(10,3) null`
- `fee_usd numeric(12,2) not null`
- `notes text null`

索引：

- `idx_fee_items_schedule_tier (schedule_version_id, size_tier)`

## 4.3.10 `product_cost_estimates`

用途：商品毛利估算快照。

字段：

- `id bigint pk`
- `product_id bigint not null`
- `parameter_version_id bigint null`
- `fee_schedule_version_id bigint null`
- `product_cost_usd numeric(12,2) null`
- `product_cost_source varchar(50) not null`
- `headhaul_cost_usd numeric(12,2) null`
- `fba_fee_usd numeric(12,2) null`
- `referral_fee_usd numeric(12,2) null`
- `estimated_gross_margin numeric(8,2) null`
- `margin_confidence varchar(20) not null`
- `is_manual_override boolean not null default false`
- `manual_override_reason text null`
- `estimated_at timestamptz not null`
- `created_at timestamptz not null`

索引：

- `idx_product_cost_estimates_product_time (product_id, estimated_at desc)`
- `idx_product_cost_estimates_manual (is_manual_override)`

## 4.3.11 `product_scores`

用途：评分结果快照。

字段：

- `id bigint pk`
- `product_id bigint not null`
- `demand_score numeric(8,2) not null default 0`
- `competition_score numeric(8,2) not null default 0`
- `trend_score numeric(8,2) not null default 0`
- `profit_score numeric(8,2) not null default 0`
- `total_score numeric(8,2) not null default 0`
- `grade varchar(10) not null`
- `score_version varchar(50) not null`
- `created_at timestamptz not null`

索引：

- `idx_product_scores_product_time (product_id, created_at desc)`
- `idx_product_scores_grade_total (grade, total_score desc)`

## 4.3.12 `push_batches`

用途：每日推送批次。

字段：

- `id bigint pk`
- `batch_date date not null`
- `channel varchar(50) not null`
- `candidate_count int not null default 0`
- `sent_count int not null default 0`
- `send_status varchar(30) not null`
- `snapshot_path text null`
- `created_at timestamptz not null`

索引：

- `idx_push_batches_date (batch_date desc)`

## 4.3.13 `push_batch_items`

用途：推送批次中的商品明细。

字段：

- `id bigint pk`
- `batch_id bigint not null`
- `product_id bigint not null`
- `rank_position int not null`
- `push_reason_summary text null`
- `clicked_at timestamptz null`
- `created_at timestamptz not null`

索引：

- `idx_push_items_batch_rank (batch_id, rank_position)`
- `idx_push_items_product (product_id)`

## 4.3.14 `product_decisions`

用途：人工决策记录。

字段：

- `id bigint pk`
- `product_id bigint not null`
- `decision_stage varchar(50) not null`
- `decision_result varchar(30) not null`
- `reason_tags jsonb not null`
- `reason_text text null`
- `operator_id bigint null`
- `operator_name varchar(100) not null`
- `decided_at timestamptz not null`
- `created_at timestamptz not null`

索引：

- `idx_product_decisions_product_time (product_id, decided_at desc)`
- `idx_product_decisions_result (decision_result)`

## 4.3.15 `task_runs`

用途：定时任务主表。

字段：

- `id bigint pk`
- `task_name varchar(100) not null`
- `task_type varchar(50) not null`
- `status varchar(30) not null`
- `started_at timestamptz null`
- `finished_at timestamptz null`
- `total_count int not null default 0`
- `success_count int not null default 0`
- `failed_count int not null default 0`
- `error_summary text null`
- `payload jsonb null`
- `created_at timestamptz not null`

索引：

- `idx_task_runs_type_created (task_type, created_at desc)`
- `idx_task_runs_status (status)`

## 4.3.16 `task_run_items`

用途：任务级逐商品处理明细。

字段：

- `id bigint pk`
- `task_run_id bigint not null`
- `product_id bigint null`
- `raw_scan_record_id bigint null`
- `status varchar(30) not null`
- `error_message text null`
- `meta jsonb null`
- `created_at timestamptz not null`

索引：

- `idx_task_run_items_task_status (task_run_id, status)`
- `idx_task_run_items_product (product_id)`

## 4.4 关键关系

```text
raw_scan_records -> products
products -> product_validations
products -> google_trend_validations
products -> product_cost_estimates
products -> product_scores
products -> product_decisions
push_batches -> push_batch_items -> products
task_runs -> task_run_items
```

## 4.5 建议视图

## 4.5.1 `v_latest_product_snapshot`

用途：候选池列表页直接读取的聚合视图。

字段示例：

- 商品基础信息
- 最新卖家精灵验证结果
- 最新 Google Trends 结果
- 最新成本估算
- 最新评分
- 最近一次人工决策

这样前端列表页不需要拼接多个接口。

## 5. 后端任务设计

## 5.1 任务总览

### `ScanJob`

输入：

- 扫描源配置
- 类目 Gate 规则

输出：

- `raw_scan_records`
- `task_runs`
- `task_run_items`

### `CategoryGateJob`

输入：

- 新增 `raw_scan_records`
- `category_gate_rules`

输出：

- 更新 `gate_status`
- 合格商品写入或更新 `products`

### `SellerSpriteValidationJob`

输入：

- 待验证的 `products`

输出：

- `product_validations`
- 验证截图

### `GoogleTrendValidationJob`

输入：

- 已有主关键词的 `products`

输出：

- `google_trend_validations`

### `CostEstimateJob`

输入：

- 最新验证数据
- 生效中的成本参数
- 生效中的 FBA 文件

输出：

- `product_cost_estimates`

### `ScoringJob`

输入：

- 最新验证数据
- 最新趋势数据
- 最新成本估算
- 当前规则配置

输出：

- `product_scores`
- 更新 `products.current_status`

### `PushJob`

输入：

- 当天高分商品

输出：

- `push_batches`
- `push_batch_items`
- 飞书推送消息

## 5.2 任务状态机

统一状态：

- `pending`
- `running`
- `success`
- `partial_success`
- `failed`
- `cancelled`

重试建议：

- RPA 失败：最多 2 次
- Google Trends 失败：最多 2 次
- 推送失败：最多 3 次
- 文件导入失败：不自动重试，需人工修复

## 5.3 幂等规则

- 同一商品 24 小时内不重复跑卖家精灵验证，除非人工触发
- 同一商品 24 小时内不重复跑 Google Trends，除非关键词被改写
- 同一日推送批次默认只生成 1 次，重发只复用同一批次

## 6. API 详细设计

接口默认前缀：`/api/v1`

响应建议统一结构：

```json
{
  "code": 0,
  "message": "ok",
  "data": {}
}
```

错误结构：

```json
{
  "code": 40001,
  "message": "invalid keyword override",
  "data": null
}
```

## 6.1 概览接口

### `GET /api/v1/dashboard/overview`

用途：任务中心首页概览

返回：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "today_scanned": 128,
    "today_blocked": 46,
    "today_validated": 62,
    "today_trend_checked": 59,
    "today_pushed": 12,
    "trend_conflicts": 7,
    "pending_manual_reviews": 15
  }
}
```

## 6.2 任务接口

### `GET /api/v1/tasks`

查询参数：

- `task_type`
- `status`
- `page`
- `page_size`

### `POST /api/v1/tasks/scan/run`

用途：手动触发扫描任务

请求：

```json
{
  "source_types": ["amazon_new_releases", "seller_sprite_growth_rank"],
  "force": false
}
```

返回：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "task_run_id": 1024,
    "status": "pending"
  }
}
```

### `POST /api/v1/tasks/{id}/retry`

用途：重试失败任务

## 6.3 商品列表接口

### `GET /api/v1/products`

查询参数：

- `status`
- `category`
- `grade`
- `is_priority`
- `trend_conflict`
- `page`
- `page_size`

返回字段建议：

```json
{
  "code": 0,
  "message": "ok",
  "data": {
    "items": [
      {
        "id": 1,
        "asin": "B0XXXXXXX",
        "title": "Dog Chew Toy",
        "category": "Pet Supplies",
        "price": 29.99,
        "monthly_sales": 520,
        "sales_growth": 18.2,
        "google_trend_direction": "up",
        "estimated_gross_margin": 42.5,
        "margin_confidence": "medium",
        "total_score": 81.2,
        "grade": "A",
        "current_status": "manual_review",
        "trend_conflict_flag": false
      }
    ],
    "pagination": {
      "page": 1,
      "page_size": 20,
      "total": 128
    }
  }
}
```

### `GET /api/v1/products/{id}`

用途：商品详情页

返回应包含：

- 商品基础信息
- 最新卖家精灵验证结果
- 最新 Google Trends 结果
- 最新成本估算
- 最新评分
- 历史决策

## 6.4 商品操作接口

### `POST /api/v1/products/{id}/priority`

请求：

```json
{
  "is_priority": true
}
```

### `POST /api/v1/products/{id}/keyword-override`

用途：人工修正 Google Trends 主关键词

请求：

```json
{
  "primary_keyword": "dog training pad with pheromone"
}
```

规则：

- 提交后应触发新的 `GoogleTrendValidationJob`

### `POST /api/v1/products/{id}/cost-override`

用途：人工修正商品成本

请求：

```json
{
  "product_cost_usd": 3.8,
  "reason": "1688 自动匹配不准，按供应商报价修正"
}
```

规则：

- 提交后应新增一条 `product_cost_estimates`
- `is_manual_override = true`
- 同时触发重新评分

## 6.5 决策接口

### `POST /api/v1/products/{id}/decisions`

请求：

```json
{
  "decision_stage": "mvp_manual_review",
  "decision_result": "reject",
  "reason_tags": ["competition_high", "margin_low"],
  "reason_text": "评论门槛太高，毛利不稳定"
}
```

校验规则：

- `reject` 至少 1 个 `reason_tag`
- `recommend` 必须有 `reason_text`
- 成功后更新 `products.current_status`

### `GET /api/v1/decisions`

查询参数：

- `decision_result`
- `operator_name`
- `date_from`
- `date_to`

## 6.6 配置接口

### `GET /api/v1/config/rules`

### `PUT /api/v1/config/rules`

请求示例：

```json
{
  "min_monthly_sales": 300,
  "min_sales_growth": 10,
  "max_rating": 4.0,
  "max_review_count": 100,
  "min_price": 25,
  "min_estimated_gross_margin": 25,
  "google_trends_geo": "US",
  "google_trends_windows": ["90d", "12m"]
}
```

### `GET /api/v1/config/category-gates`

### `PUT /api/v1/config/category-gates`

支持整表覆盖或单条更新。

### `GET /api/v1/config/cost-parameters`

### `POST /api/v1/config/cost-parameters`

请求示例：

```json
{
  "effective_date": "2026-03-08",
  "headhaul_rmb_per_kg": 15.0,
  "usd_cny_rate": 7.18,
  "default_referral_fee_rate": 15.0,
  "notes": "周度维护"
}
```

### `POST /api/v1/config/amazon-fee-schedules/import`

用途：导入 Amazon 官方 FBA 文件

表单字段：

- `file`
- `version_name`
- `effective_date`

## 6.7 推送接口

### `GET /api/v1/push-batches`

### `GET /api/v1/push-batches/{id}`

### `POST /api/v1/push-batches/{id}/resend`

用途：按原批次重发，不重新计算候选品。

## 7. 前端页面与 API 映射

## 7.1 扫描任务中心

调用接口：

- `GET /api/v1/dashboard/overview`
- `GET /api/v1/tasks`
- `POST /api/v1/tasks/scan/run`
- `POST /api/v1/tasks/{id}/retry`

## 7.2 候选品池

调用接口：

- `GET /api/v1/products`
- `POST /api/v1/products/{id}/priority`

## 7.3 商品详情页

调用接口：

- `GET /api/v1/products/{id}`
- `POST /api/v1/products/{id}/keyword-override`
- `POST /api/v1/products/{id}/cost-override`
- `POST /api/v1/products/{id}/decisions`

## 7.4 决策记录页

调用接口：

- `GET /api/v1/decisions`

## 7.5 规则配置页

调用接口：

- `GET /api/v1/config/rules`
- `PUT /api/v1/config/rules`

## 7.6 类目策略中心

调用接口：

- `GET /api/v1/config/category-gates`
- `PUT /api/v1/config/category-gates`

## 7.7 成本参数中心

调用接口：

- `GET /api/v1/config/cost-parameters`
- `POST /api/v1/config/cost-parameters`
- `POST /api/v1/config/amazon-fee-schedules/import`

## 7.8 推送记录页

调用接口：

- `GET /api/v1/push-batches`
- `GET /api/v1/push-batches/{id}`
- `POST /api/v1/push-batches/{id}/resend`

## 8. 建议开发顺序

## 8.1 第一批

- 数据库建表
- 种子数据脚本与本地样本导入
- 任务主表和任务状态
- 商品主表与候选池接口
- 类目 Gate

## 8.2 第二批

- 卖家精灵验证任务
- Google Trends 验证任务
- 商品详情页接口

## 8.3 第三批

- 成本参数中心
- 成本估算
- 评分与推送

## 8.4 第四批

- 人工决策
- 推送记录
- 参数配置页

## 9. 开发注意事项

- 不建议一开始就上复杂权限系统，MVP 可先用内部账号
- 不建议一开始就做实时消息，先做定时推送
- 不建议把所有逻辑耦合进前端，评分和验证必须在后端完成
- Google Trends 与卖家精灵可能冲突，前端必须支持“冲突标记”
- 所有人工覆盖动作必须保留审计记录
- 建议开发环境先跑 `python3 -m src.db.seed --preview`，确认样本映射和状态分布后再导入数据库
- 当前种子脚本文件为 [seed.py](/Users/feynman/Documents/codex/src/db/seed.py)，默认使用本地 `test_report_pet_supplies.xlsx` 初始化演示数据
