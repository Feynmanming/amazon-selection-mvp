# 当前状态总览

更新日期：2026-03-08

## 已完成

- SQLite 本地开发链路已打通
- FastAPI 后端骨架已完成
- Streamlit 中文管理台已完成
- 任务中心、调度器、系统内推送、人工决策留痕已完成
- 样本数据驱动的扫描、验证、打分、推送、决策链路已通过冒烟测试
- SellerSprite 专用自动化 Chrome profile 已建立并可识别为已登录
- `storage_state.json` 已可自动导出与刷新
- SellerSprite `product-research` 真实内部接口已抓到
- `product-research` 返回字段已完成首轮映射
- 已新增真实扫描源模块：
  - `/Users/feynman/Documents/codex/src/integrations/seller_sprite_product_research.py`
- SellerSprite 真实扫描源已稳定到 provider 层
- SellerSprite 任意候选 ASIN 的真实验证已打通
  - 当前验证器改为优先抓取 `competitor-lookup` 结果页内部 JSON
  - 已验证可返回：
    - `monthly_sales`
    - `sales_growth`
    - `rating`
    - `review_count`
    - `days_on_market`
    - `monthly_revenue`
    - `size_tier`
    - `fba_fee`
    - `category_path`
- Google Trends 趋势校验已具备真实可用后备源
  - 优先尝试 Google Trends 官方
  - 官方失败时，自动回退到 SellerSprite `keyword-miner` 趋势序列
  - 当前 live 验收状态为：
    - `trend_status = manual_override`
    - `source = seller_sprite_keyword_trends_fallback`

## 未完成

- Google Trends 官方直连稳定性

## 风险判断

当前最大风险不是系统骨架，而是 Google Trends 官方外部限流：

- Google Trends 官方页面与接口当前都返回 `429 Too Many Requests`
- 即使用完整 Chrome 非 headless 打开页面，仍然是 429
- 当前系统已通过 SellerSprite 后备源实现真实趋势校验
- 但不能把这条链路描述为“Google 官方稳定直连”

## 当前建议

SellerSprite 线当前已经有两条稳定链路：

- `/Users/feynman/Documents/codex/src/integrations/capture_seller_sprite_product_research.py`
- `/Users/feynman/Documents/codex/data/seller_sprite/captures/20260308_172310_product_research`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_rpa.py`

当前新状态：

- “成功抓包链路固化成稳定扫描器”已经完成
- “任意候选 ASIN 稳定验证”已经完成
- 当前剩余未解决项变成：
  - Google Trends 官方直连优化

## 验收状态

### 已达成

- 候选商品入池
- 类目 Gate
- 成本估算
- 评分排序
- 系统内推送
- 人工决策理由入库
- 历史查询
- 卖家精灵真实扫描
- 卖家精灵任意 ASIN 实时验证
- 趋势校验真实可用（当前通过 SellerSprite 后备源）

### 未达成

- Google Trends 官方稳定直连

## 相关文件

- `/Users/feynman/Documents/codex/docs/task-memory-20260308.md`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_rpa.py`
- `/Users/feynman/Documents/codex/src/integrations/probe_seller_sprite_page.py`
- `/Users/feynman/Documents/codex/src/tasks/executor.py`
