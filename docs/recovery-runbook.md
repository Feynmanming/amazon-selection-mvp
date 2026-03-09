# 恢复运行手册

## 1. 启动本地环境

```bash
cd /Users/feynman/Documents/codex
bash /Users/feynman/Documents/codex/scripts/dev_local.sh --port 8502
```

浏览器打开：

- [http://localhost:8502](http://localhost:8502)

## 2. 常用验证命令

初始化数据库：

```bash
cd /Users/feynman/Documents/codex
python3 -m src.db.init_db --with-seed
```

运行冒烟测试：

```bash
python3 /Users/feynman/Documents/codex/scripts/smoke_mvp.py
```

执行待处理任务：

```bash
python3 -m src.tasks.run_pending --limit 1
```

运行每日调度：

```bash
python3 -m src.tasks.scheduler --execute
```

## 3. SellerSprite 相关

专用浏览器 profile：

- `/Users/feynman/Documents/codex/data/chrome_profiles/seller_sprite`

登录态文件：

- `/Users/feynman/Documents/codex/data/seller_sprite/storage_state.json`

重新刷新登录态：

```bash
cd /Users/feynman/Documents/codex
PYTHONPYCACHEPREFIX=/Users/feynman/Documents/codex/data/.pycache python3 -m src.integrations.bootstrap_seller_sprite_profile --profile Default
```

页面探测：

```bash
cd /Users/feynman/Documents/codex
PYTHONPYCACHEPREFIX=/Users/feynman/Documents/codex/data/.pycache python3 -m src.integrations.probe_seller_sprite_page --headless --dump-links --wait-ms 8000 --url https://www.sellersprite.com/v3/product-research
```

## 4. 恢复优先顺序

1. 先读 `/Users/feynman/Documents/codex/docs/task-memory-20260308.md`
2. 再读 `/Users/feynman/Documents/codex/docs/current-status.md`
3. 再看 `/Users/feynman/Documents/codex/src/integrations/seller_sprite_rpa.py`
4. 然后继续调 SellerSprite 内部 API 方案

## 5. 注意事项

- SellerSprite 凭据只保存在本机 `.env`
- 不要把 `.env`、`storage_state.json`、自动化浏览器 profile 提交到 git
- 当前未完成项是“真实外部数据链路”，不是数据库和页面骨架
