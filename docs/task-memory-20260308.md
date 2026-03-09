# 任务记忆文件（2026-03-08）

## 当前目标

修复并完成美区 Amazon 选品系统 MVP 中两个未达标的 blocker：

1. `SellerSprite` 真实 RPA/验证链路
2. `Google Trends` 真实交叉验证链路

## 当前结论

### 已达成

- 本地 SQLite + FastAPI + Streamlit 管理台闭环可运行
- 样本数据驱动的扫描、入池、评分、推送、人工决策留痕通过
- `scripts/smoke_mvp.py` 可通过
- `scripts/check_live_integrations.py` 可运行并输出当前 live 集成验收结果
- SellerSprite 专用自动化 Chrome profile 已建立
- SellerSprite 专用 profile 已可识别为 `authenticated`
- `storage_state.json` 已能从专用 profile 导出并刷新
- headless 模式下访问 `v3/product-research` 已能保持认证态
- SellerSprite `product-research` 真实扫描源已稳定到 provider 层：
  - `row_count = 20`
  - `first_asin = B0040QYLW8`
  - `first_growth = 1.00`
- SellerSprite 任意候选 ASIN 的实时验证已打通
  - 当前验证器改为优先读取 `competitor-lookup` 结果页内部 JSON
  - 实测 ASIN：`B0CT9R7WN5`
  - 当前返回：
    - `monthly_sales = 7000`
    - `sales_growth = -0.3`
    - `rating = 4.5`
    - `review_count = 429181`
    - `days_on_market = 764`
    - `monthly_revenue = 174930.0`
    - `size_tier = 大号标准尺寸`
    - `fba_fee = 6.82`
    - `category_path = 家居用品:床上用品:儿童床上用品:桌子:枕套套装`
- 趋势校验链路已具备真实可用后备源
  - Google Trends 官方当前仍可能失败
  - 失败时自动回退到 SellerSprite `keyword-miner` 的关键词趋势序列
  - 当前 `check_live_integrations.py` 实测：
    - `google_trends.ok = true`
    - `status = manual_override`
    - `source = seller_sprite_keyword_trends_fallback`

### 未达成

- Google Trends 官方稳定直连仍未达成
- 当前系统不再写样本假数据，而是在官方失败时切真实后备源

## 已验证的关键事实

### SellerSprite

- `bootstrap_seller_sprite_profile` 现已能输出：
  - `Detected session state: authenticated`
  - `Saved storage state: /Users/feynman/Documents/codex/data/seller_sprite/storage_state.json`
- `probe_seller_sprite_page` 对 `v3/product-research` 返回：
  - `Session state: authenticated`
- 已成功抓到 `product-research` 页面背后的真实接口：
  - `GET /v3/api/product-research/init`
  - `POST /v3/api/product-research`
- 成功抓包目录：
  - `/Users/feynman/Documents/codex/data/seller_sprite/captures/20260308_172310_product_research`
- 成功抓包结果显示：
  - 查询结果页标题为 `查询结果|选产品|卖家精灵`
  - `capture_keys` 包含 `product_research_init` 与 `product_research_search`
- `product_research_search` 请求体已确认至少包含：
  - `market`
  - `page`
  - `size`
  - `monthName`
  - `selectType`
  - `order.field`
  - `order.desc`
  - `nodeIdPaths`
  - `sellerTypes`
  - `pkgDimensionTypeList`
- `product_research_search` 返回体 `data.items` 中已确认可直接映射的字段包括：
  - `asin`
  - `title`
  - `brand`
  - `categoryName`
  - `nodeLabelPathLocale`
  - `price`
  - `rating`
  - `reviews`
  - `availableDays`
  - `amzUnit`
  - `amzUnitTrends`
  - `fba`
  - `dimensionType`
  - `pkgDimensionType`
  - `newRelease`
- `v3/competitor-lookup` 页面真实可见控件包括：
  - 站点选择
  - 月份选择
  - 关键词输入
  - 品牌输入
  - 卖家输入
  - `父(子)体ASIN或产品链接` 组件
  - `立即查询`

### SellerSprite 页面差异

- `headless + 直接打开 competitor-lookup 结果 URL` 时，经常出现：
  - `搜索结果数: 0`
  - `很抱歉，暂无结果！`
- `headed` 模式与 `headless` 模式表现并不一致
- `product-research` 的“页面点击筛选并截获响应”链路当前已稳定到 provider 层
- `competitor-lookup` 不再依赖输入组件写值
- 当前稳定做法是：
  - 直接带 `asins` 查询参数打开结果页
  - 监听 `/v3/api/competing-lookup`
  - 从 `data.items` 中按目标 ASIN 取匹配记录
- 已确认请求体可包含：
  - `asins: ["B0CT9R7WN5"]`
- 已确认返回列表中包含目标 ASIN 本身，而不只是相似竞品

### Google Trends

- 已新增真实适配器：
  - `/Users/feynman/Documents/codex/src/integrations/google_trends.py`
- 已新增 SellerSprite 趋势后备源：
  - `/Users/feynman/Documents/codex/src/integrations/seller_sprite_keyword_trends.py`
- 当前实测结果：
  - Google Trends 官方接口/页面仍可能失败
  - 当前系统会自动回退到 SellerSprite `keyword-miner`
  - `keyword-miner` 真实接口：
    - `POST https://www.sellersprite.com/v3/api/keyword-miner`
  - 已确认返回字段包含：
    - `keyword`
    - `trends[].month`
    - `trends[].search`
    - `searches`
    - `purchases`
  - 当前趋势方向由 `trends[].search` 序列计算而来

## 关键文件

### 真实集成相关

- `/Users/feynman/Documents/codex/src/integrations/config.py`
- `/Users/feynman/Documents/codex/src/integrations/bootstrap_seller_sprite_profile.py`
- `/Users/feynman/Documents/codex/src/integrations/capture_seller_sprite_product_research.py`
- `/Users/feynman/Documents/codex/src/integrations/google_trends.py`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_keyword_trends.py`
- `/Users/feynman/Documents/codex/src/integrations/probe_seller_sprite_page.py`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_session.py`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_login.py`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_rpa.py`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_product_research.py`

### 执行链路

- `/Users/feynman/Documents/codex/src/tasks/executor.py`
- `/Users/feynman/Documents/codex/src/integrations/providers.py`
- `/Users/feynman/Documents/codex/scripts/check_live_integrations.py`

### 设计文档

- `/Users/feynman/Documents/codex/docs/amazon-selection-mvp-prd-v1.md`
- `/Users/feynman/Documents/codex/docs/amazon-selection-mvp-tech-spec-v1.md`

## 当前建议路线

### 1. SellerSprite

SellerSprite 当前已达成 MVP 级可用，不再是 blocker。

推荐顺序：

1. 保持当前 `product-research` 稳定扫描源
2. 保持当前 `competitor-lookup` JSON 抽取验证链路
3. 后续若要提速，再把这两条链路改造成更轻量的内部 API 调用
4. 当前主要研发注意力切到 Google Trends 官方直连优化；现阶段替代来源已可用

### 2. Google Trends

建议新增一个真实适配器：

- 输入：`keyword`, `geo=US`
- 输出：
  - `trend_direction_90d`
  - `trend_direction_12m`
  - `seasonality_flag`
  - `result_link`
  - 可选 `screenshot_path`

可接受的 MVP 方案：

- Playwright 打开 Google Trends 官方页面并读取趋势摘要
- 失败时落库为 `validation_status=failed`
- 不得再写样本占位结果冒充真实数据

## 已完成的安全约束

- `.env` 已加入 `.gitignore`
- `/data/chrome_profiles/` 已加入 `.gitignore`
- `/data/seller_sprite/` 已加入 `.gitignore`
- SellerSprite 私有凭据只保存在本机 `.env`

## 恢复上下文时优先检查

1. `docs/task-memory-20260308.md`
2. `src/integrations/seller_sprite_rpa.py`
3. `src/integrations/seller_sprite_login.py`
4. `src/tasks/executor.py`
