# 海外选品自动化分析系统 (MVP)

基于 PRD v3 第一阶段实现，提供：

- S0 硬性指标自动过滤（含淘汰原因）
- S2 市场集中度分析（CR10/CR20/品牌集中度/AMZ占比）
- S3 利润测算与 ROI 判定
- 六维评分雷达图
- 合规红线筛查与认证提示
- 投决卡 Excel/HTML 报告导出

## 任务记忆与恢复

为避免上下文丢失，当前任务已经额外写入仓库文档。

- [任务索引](/Users/feynman/Documents/codex/docs/task-index.md)
- [任务记忆（2026-03-08）](/Users/feynman/Documents/codex/docs/task-memory-20260308.md)
- [当前状态总览](/Users/feynman/Documents/codex/docs/current-status.md)
- [恢复运行手册](/Users/feynman/Documents/codex/docs/recovery-runbook.md)

如果中断后要继续，建议按上面的顺序阅读。

## 运行

```bash
python3 -m pip install --user -r requirements.txt
python3 -m streamlit run app.py
```

启动后左侧有两个工作台：

- `MVP 管理台`：连接本地数据库，查看候选池、任务、推送、决策和规则
- `传统上传分析台`：保留原有上传 Excel/CSV 做 S0/S2/S3 分析的能力

## 运行 API

安装依赖后可启动最小后端：

```bash
python3 -m uvicorn src.api.app:app --reload
```

默认接口：

- `GET /api/v1/health`
- `GET /api/v1/dashboard/overview`
- `GET /api/v1/inbox`
- `POST /api/v1/inbox/items/{id}/read`
- `GET /api/v1/tasks`
- `POST /api/v1/tasks/scan/run`
- `POST /api/v1/tasks/scheduler/run`
- `POST /api/v1/tasks/{id}/retry`
- `POST /api/v1/tasks/{id}/execute`
- `POST /api/v1/tasks/execute-pending`
- `GET /api/v1/products`
- `GET /api/v1/products/{id}`
- `GET /api/v1/decisions`
- `POST /api/v1/products/{id}/decisions`
- `GET /api/v1/config/rules`
- `GET /api/v1/config/category-gates`
- `GET /api/v1/config/cost-parameters`
- `GET /api/v1/push-batches`
- `GET /api/v1/push-batches/{id}`

说明：

- `POST /api/v1/push-batches/{id}/resend` 已预留，但当前 MVP 明确返回 `501 not implemented`

侧边栏支持阈值预设：
- `PRD默认(严格)`：完全按文档默认红线
- `宠物类实战`：针对宠物类高评分/高评论特征的宽松筛选

## 预期输入字段（支持中英文别名映射）

- 必要：`月销量`、`月销量增长率`、`评分`、`价格($)`、`评分数`、`毛利率`
- 推荐：`小类目`、`月销售额($)`、`品牌`、`BuyBox类型`、`FBA($)`、`包装重量`、`包装尺寸分段`、`商品TDC($)`

缺失字段会导致对应模块降级（例如缺 `price` 时无法做 S3）。

## 数据库初始化

### 本地开发推荐路径

这台机器如果没有 `PostgreSQL / Docker / Homebrew`，建议先直接使用本地 SQLite 开发库。

如果你想从任意目录一条命令启动，直接运行：

```bash
bash /Users/feynman/Documents/codex/scripts/dev_local.sh
```

如果只想初始化数据库，不立刻启动页面：

```bash
bash /Users/feynman/Documents/codex/scripts/dev_local.sh --init-only
```

这个脚本是幂等的：

- 第一次运行会建库并导入种子数据
- 后续重复运行会检测到已有商品数据，并自动跳过重复导入

### 1. 配置环境变量

复制环境变量模板：

```bash
cp .env.example .env
```

默认就是本地 SQLite：

```bash
export DATABASE_URL='sqlite:///./data/amazon_selection.db'
```

### 2. 安装依赖

```bash
python3 -m pip install --user -r requirements.txt
```

### 3. 一键初始化本地数据库并导入种子数据

```bash
python3 -m src.db.init_db --with-seed
```

### 4. 启动 API

```bash
python3 -m uvicorn src.api.app:app --reload
```

### 5. 可选：只预览种子数据，不写数据库

```bash
python3 -m src.db.seed --preview
```

### 6. 验证迁移链路

```bash
python3 -m src.db.validate_migrations
```

这个命令会自动完成：

- 在本地 SQLite 临时库上执行 `alembic upgrade -> downgrade -> upgrade`
- 离线生成 PostgreSQL 的 Alembic 升级 SQL
- 按 PostgreSQL 方言编译 ORM 建表语句

### 7. 运行 MVP 冒烟测试

```bash
python3 /Users/feynman/Documents/codex/scripts/smoke_mvp.py
```

这个脚本会自动验证：

- 建库与导入种子数据
- 健康检查、概览、候选池、详情、任务、推送、配置接口
- 人工决策的成功与失败分支
- 前端中文翻译层的核心映射

### 8. 执行待处理扫描任务

如果你已经在页面里创建了扫描任务，也可以直接用 CLI 执行：

```bash
python3 -m src.tasks.run_pending --limit 1
```

这个命令会真实消费 `pending` 的扫描任务，并写入：

- `raw_scan_records`
- `products`
- `product_validations`
- `google_trend_validations`
- `product_cost_estimates`
- `product_scores`
- `push_batches`
- `task_run_items`

### 9. 运行每日调度器

如果你希望系统按规则中心里的 `scan_time` 生成当天扫描任务，可以直接运行：

```bash
python3 -m src.tasks.scheduler --execute
```

常用参数：

- `--execute`：创建当天扫描任务后立即执行
- `--allow-early`：忽略 `scan_time`，立即创建当天任务

说明：

- 每天只会创建一个 `daily_scan_YYYY-MM-DD` 任务
- 如果当天任务已经存在，调度器不会重复创建
- 如果当天任务存在且仍是 `pending/failed`，加 `--execute` 会直接执行它

## 集成模式切换

当前任务执行器已经支持按环境变量切换扫描与验证来源：

- `SCAN_PIPELINE_MODE=sample`
  直接使用仓库内样本工作簿，适合本地开发和演示。
- `SCAN_PIPELINE_MODE=hybrid`
  启用适配器层，允许不同来源混合：
  - `AMAZON_SCAN_MODE=sample|http_html`
  - `SELLER_SPRITE_SCAN_MODE=sample|file_export|product_research_api`
  - `SELLER_SPRITE_VALIDATION_MODE=sample|browser_rpa`

### 推荐的实际落地顺序

第一步先跑通混合模式但仍使用样本验证：

```bash
export SCAN_PIPELINE_MODE=hybrid
export AMAZON_SCAN_MODE=sample
export SELLER_SPRITE_SCAN_MODE=file_export
export SELLER_SPRITE_GROWTH_EXPORT_PATH=/absolute/path/to/seller_sprite_growth_export.xlsx
export SELLER_SPRITE_VALIDATION_MODE=sample
```

这样可以先把“卖家精灵增速榜导出文件 -> 系统入池 -> 自动评分 -> 推送”跑通。

### SellerSprite `product-research` 真实扫描源

如果要尝试直接使用 SellerSprite 已登录网页端的真实数据：

```bash
export SCAN_PIPELINE_MODE=hybrid
export SELLER_SPRITE_SCAN_MODE=product_research_api
export SELLER_SPRITE_HEADLESS=false
```

说明：

- 当前实现基于 SellerSprite `product-research` 页面内部接口
- 该链路已抓到真实请求和返回结构
- 目前稳定性仍在调优中，若遇到空结果，优先回看：
  - `/Users/feynman/Documents/codex/docs/task-memory-20260308.md`
  - `/Users/feynman/Documents/codex/data/seller_sprite/captures/20260308_172310_product_research`

### Amazon 新品榜 HTTP 抓取

如果要尝试直接抓 Amazon 新品榜，可配置：

```bash
export SCAN_PIPELINE_MODE=hybrid
export AMAZON_SCAN_MODE=http_html
export AMAZON_NEW_RELEASES_URLS='https://www.amazon.com/gp/new-releases/pet-supplies'
export SELLER_SPRITE_VALIDATION_MODE=sample
```

说明：

- 这是一个 best-effort HTML 解析器，适合作为 MVP 验证路径
- Amazon 页面结构变化或反爬策略变化时，可能需要调整解析器
- 在没有真实卖家精灵验证前，系统会优先回退到样本库做匹配补齐

### 卖家精灵浏览器 RPA 验证

如果要切到浏览器自动化验证：

```bash
export SCAN_PIPELINE_MODE=hybrid
export SELLER_SPRITE_VALIDATION_MODE=browser_rpa
export SELLER_SPRITE_PRODUCT_URL_TEMPLATE='https://www.sellersprite.com/v2/asin/{asin}'
export SELLER_SPRITE_CHROME_USER_DATA_DIR='/Users/feynman/Documents/codex/data/chrome_profiles/seller_sprite'
export SELLER_SPRITE_CHROME_PROFILE_NAME='Default'
export SELLER_SPRITE_CHROME_EXECUTABLE='/Applications/Google Chrome.app/Contents/MacOS/Google Chrome'
export SELLER_SPRITE_STORAGE_STATE_PATH='/Users/feynman/Documents/codex/data/seller_sprite/storage_state.json'
export SELLER_SPRITE_HEADLESS=true
```

额外安装：

```bash
python3 -m pip install --user playwright
python3 -m playwright install chromium
```

说明：

- 当前 RPA 会优先复用本地 `storage_state.json`，只有在没有登录态文件时才回退到可视 Chrome profile。
- 当前验证器会优先走 `competitor-lookup` 结果页内部 JSON，而不是继续依赖页面正文正则。
- 正式跑每日任务时，建议 `SELLER_SPRITE_HEADLESS=true`，避免每天弹窗。
- 如果检测到 SellerSprite 仍是“游客态”，任务会明确报错并要求重新 bootstrap。

### 真实集成验收

如果要一次性检查当前 live 集成状态：

```bash
PYTHONPYCACHEPREFIX=/Users/feynman/Documents/codex/data/.pycache \
python3 /Users/feynman/Documents/codex/scripts/check_live_integrations.py
```

当前这条脚本会检查：

- SellerSprite `product-research` 真实扫描
- SellerSprite 任意 ASIN 实时验证
- Google Trends 真实抓取

说明：

- 当前 SellerSprite 两条链路已可返回真实结构化数据
- Google Trends 当前策略是：
  - 优先尝试 Google Trends 官方
  - 官方失败时，自动回退到 SellerSprite `keyword-miner` 趋势序列
- 如果 live 验收里看到：
  - `status=manual_override`
  - `source=seller_sprite_keyword_trends_fallback`
  说明趋势校验仍然可用，但来源不是 Google 官方直连

### 卖家精灵自动化浏览器初始化

推荐先初始化一个**独立自动化 Chrome profile**，不要直接复用你日常使用的 Chrome 用户目录。

```bash
python3 -m src.integrations.bootstrap_seller_sprite_profile --profile Default
```

这个脚本会打开项目自己的自动化浏览器目录：

- `/Users/feynman/Documents/codex/data/chrome_profiles/seller_sprite`

你只需要在里面登录一次 SellerSprite。脚本在你确认后会：

- 校验当前是否还是游客态
- 导出 `/Users/feynman/Documents/codex/data/seller_sprite/storage_state.json`
- 供后续 headless RPA 任务直接复用

安全说明：

- 不要把账号密码写进代码、README 或可提交文件。
- 如果确实要做自动登录，只把 `SELLER_SPRITE_USERNAME/SELLER_SPRITE_PASSWORD` 放在本机 `.env`，该文件已加入 `.gitignore`。

### 卖家精灵校准脚本

仓库已经提供了本地校准脚本：

```bash
python3 -m src.integrations.calibrate_seller_sprite --profile 'Default'
```

它会：

- 复用项目自己的 SellerSprite 自动化 profile 打开 Chrome
- 等你手动切到一个商品详情页
- 保存当前 URL、页面截图、正文片段、字段检测结果
- 自动尝试生成 `SELLER_SPRITE_PRODUCT_URL_TEMPLATE`

校准结果会写到：

- `/Users/feynman/Documents/codex/data/seller_sprite/`
- 其中 `seller_sprite.env` 可以直接拿来抄配置

## 系统内推送

当前默认先不发飞书，扫描任务执行后会直接生成系统站内推送：

- 推送批次渠道使用 `system_inbox`
- 管理台可查看未读消息和历史推送批次
- 支持标记已读
- 支持从推送消息直接打开关联商品

## Mac 本地自动调度

如果你想让系统在本机后台自动检查并到点执行，可以直接使用仓库内的 `launchd` 模板。

启动脚本：

[`run_scheduler_cycle.sh`](/Users/feynman/Documents/codex/scripts/run_scheduler_cycle.sh)

`launchd` 模板：

[`com.codex.amazon-selection.scheduler.plist`](/Users/feynman/Documents/codex/ops/com.codex.amazon-selection.scheduler.plist)

建议加载方式：

```bash
mkdir -p ~/Library/LaunchAgents
cp /Users/feynman/Documents/codex/ops/com.codex.amazon-selection.scheduler.plist ~/Library/LaunchAgents/
launchctl unload ~/Library/LaunchAgents/com.codex.amazon-selection.scheduler.plist 2>/dev/null || true
launchctl load ~/Library/LaunchAgents/com.codex.amazon-selection.scheduler.plist
```

说明：

- `launchd` 每小时唤起一次
- 真正是否创建当天任务，由系统里的 `scan_time` 决定
- 同一天不会重复创建第二个 `daily_scan_YYYY-MM-DD`
- 日志会写到：
  - `/Users/feynman/Documents/codex/data/launchd_scheduler.stdout.log`
  - `/Users/feynman/Documents/codex/data/launchd_scheduler.stderr.log`

常见错误说明：

- `No module named 'src'`：说明你不是在项目根目录执行，或者没有使用上面的启动脚本
- `zsh: command not found: streamlit`：说明 `streamlit` 没在 shell 的 `PATH` 里，直接改用 `python3 -m streamlit run app.py`

## PostgreSQL 进阶路径

MVP 数据库层已补充：

- SQLAlchemy ORM：`src/db/`
- PostgreSQL DDL：`sql/schema_postgres.sql`
- Alembic 迁移：`alembic/`

### 1. 配置数据库连接

复制环境变量模板：

```bash
cp .env.example .env
```

设置 `DATABASE_URL`，例如：

```bash
export DATABASE_URL='postgresql+psycopg://postgres:postgres@localhost:5432/amazon_selection'
```

### 2. 安装依赖

```bash
pip install -r requirements.txt
```

### 3. 执行初始迁移

```bash
python3 -m alembic upgrade head
```

### 4. 如需直接执行 SQL

```bash
psql "$DATABASE_URL" -f sql/schema_postgres.sql
```

### 5. 预览并导入种子数据

先用本地样本表做预览，不会写数据库：

```bash
python3 -m src.db.seed --preview
```

确认无误后执行导入：

```bash
python3 -m src.db.seed
```

可选参数：

- `--limit 200`：只导入前 200 行样本
- `--excel-path /path/to/file.xlsx`：指定其它 Excel 文件
- `--allow-existing`：允许在已有商品数据时继续补充参考数据

种子数据来源说明：

- 默认读取仓库内的 `test_report_pet_supplies.xlsx`
- 真实导入 `S0淘汰` 历史样本
- 再按当前 MVP 规则重算状态，生成 `rejected / watchlist / next_round / recommended`
- 同时初始化默认类目 Gate、成本参数、FBA 费用表、Google Trends 参考结果、推送批次和人工决策记录

说明：

- 本地开发优先用 `python3 -m src.db.init_db --with-seed`
- PostgreSQL 环境推荐优先使用 `alembic upgrade head`
- `sql/schema_postgres.sql` 更适合调试、对照或手工初始化
