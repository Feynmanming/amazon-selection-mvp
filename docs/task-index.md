# 任务索引

## 当前任务

美区 Amazon 选品系统 MVP：补齐真实外部数据链路，并确保中断后可以从文件快速恢复。

## 优先阅读顺序

1. [任务记忆（2026-03-08）](/Users/feynman/Documents/codex/docs/task-memory-20260308.md)
2. [当前状态总览](/Users/feynman/Documents/codex/docs/current-status.md)
3. [恢复运行手册](/Users/feynman/Documents/codex/docs/recovery-runbook.md)
4. [MVP PRD](/Users/feynman/Documents/codex/docs/amazon-selection-mvp-prd-v1.md)
5. [MVP 技术设计](/Users/feynman/Documents/codex/docs/amazon-selection-mvp-tech-spec-v1.md)

## 当前结论

- 样本数据驱动的 MVP 闭环已通过
- 真实外部数据驱动的 MVP 尚未达标
- 当前两个 blocker：
  - SellerSprite 任意 ASIN 真实验证仍未稳定
  - Google Trends 真实抓取受外部 `429` 限流

## 当前最优先文件

- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_rpa.py`
- `/Users/feynman/Documents/codex/src/integrations/seller_sprite_login.py`
- `/Users/feynman/Documents/codex/src/integrations/providers.py`
- `/Users/feynman/Documents/codex/src/tasks/executor.py`

## 当前推荐执行顺序

1. 继续补 SellerSprite 的任意 ASIN 验证路径
2. 处理 Google Trends `429` 限流或替代策略
3. 用真实链路重新跑 MVP 验收
