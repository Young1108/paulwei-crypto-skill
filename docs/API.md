# API 参考文档（API REFERENCE）

> 面向接手的开发者与前端调用方。`paper_server.py` 暴露本地 HTTP API（默认 `http://127.0.0.1:8787`），同时托管静态前端。所有端点均为 **JSON**，统一响应约定见 §0。

---

## 0. 通用约定

所有 POST 请求（含本地免登录模式）都要带 `X-Paper-CSRF: 1`，缺失或错误返回 403。启用认证时禁止跨域预检，未登录访问 API（包括 SSE）返回 401，受保护页面返回 303 到 `/login`。

- `GET /login` 展示中文表单。`POST /login` 使用 URL 编码的 `username` 和 `password`，成功返回 JSON 并设置 24 小时 HttpOnly 会话 Cookie，失败返回 401，限速返回 429。
- `POST /logout` 注销当前会话并清除 Cookie。会话失效后 SSE 在下次推送前断开。

**响应格式**（除 SSE 流与静态文件外）：

```jsonc
// 成功
{ "ok": true, "command": "scan", "proposal": { ... }, ... }
// 失败（HTTP 400 / 500）
{ "ok": false, "error": "Paper state not initialized. Run init first." }
```

**错误码**：

| HTTP | 场景 |
|---|---|
| 200 | 成功（业务失败时 `ok=false` 也返回 200 的场景少见，多数用 400） |
| 400 | 业务错误 / 参数非法 / `PaperBotError` |
| 404 | 未知路径（回退到静态文件，找不到返回 404） |
| 500 | 未捕获异常（带 `error` 与 `trace`） |

**写操作安全性**：每个写请求内部加 `PAPER_OPERATION_LOCK` + 账本文件锁，任意并发（Web 与 CLI 同时操作）安全。

**内容类型**：请求头 `Content-Type: application/json`；响应 `application/json`。

---

## 1. GET 端点

### 1.1 `GET /api/status` — 完整状态

Web 前端的主数据源，聚合：行情、账户、持仓、挂单、草案、风控、绩效、策略模式、自动运行快照、复盘。

```jsonc
{
  "ok": true,
  "status": {
    "account": { "equity": 500.0, "cash_balance": 500.0, "initial_balance": 500.0,
                 "peak_equity": 500.0, "max_drawdown_pct": 0.0, "daily_pnl_usdt": 0.0 },
    "market": { "symbol": "BTCUSDT", "price": 64618.5, "change_pct_24h": 0.32,
                "timestamp": "...", "age_seconds": 2 },
    "position": null,                       // 或 §DATA_MODEL 3.3 结构
    "open_orders": [],
    "pending_plans": [],
    "risk": { "locked": false, "daily_realized_pnl_usdt": 0.0, "lock_threshold_usdt": -10.0 },
    "proposal_control": { "configured_cooldown_seconds": 180, "effective_cooldown_seconds": 180,
                          "cooldown_until": null },
    "strategy_mode": "strict",
    "settings": { ... },                    // §DATA_MODEL 2
    "performance": { "trade_count": 0, "wins": 0, "losses": 0, "win_rate_pct": 0,
                     "net_pnl_usdt": 0, "profit_factor": null },
    "equity_snapshots": [],
    "auto_tick": { "running": false, "mode": "tick", "auto_confirm": false,
                   "interval_seconds": 60, "tick_count": 0, ... },
    "trading_paused": false,
    "expired_items": { "plans": [], "orders": [] }
  }
}
```

### 1.2 `GET /api/health` — 健康检查 + 自动运行快照

```jsonc
{ "ok": true, "service": "paper-server", "auto_tick": { "running": false, ... } }
```

### 1.3 `GET /api/klines?interval=Min60&limit=120` — 多周期 K 线

| 参数 | 说明 | 合法值 |
|---|---|---|
| `interval` | K 线周期（默认 Min60） | `Min1/5/15/30/60`、`Hour4`、`Day1`、`Week1` |
| `limit` | 返回根数（默认 120，钳制 2–500） | 整数 |

- 后端有 15s TTL 内存缓存（`market._kline_cache`），重复请求秒回
- 非法 interval → HTTP 400 `{"ok": false, "error": "interval must be one of ..."}`

```jsonc
{
  "ok": true, "symbol": "BTC_USDT", "interval": "Min60", "count": 120,
  "candles": [
    { "time": 1234567890000, "open": 64500.0, "high": 64620.0,
      "low": 64450.0, "close": 64580.0, "volume": 12.5 }
  ]
}
```

### 1.4 `GET /api/backups` — 账本备份列表

```jsonc
{ "ok": true, "backups": [ { "name": "paper_state.20260807_000000.a1b2c3d4.json",
                             "path": "...", "size_bytes": 2048,
                             "modified_at": "2026-08-07T00:00:00Z" } ] }
```

### 1.5 `GET /api/settings` — 当前设置

```jsonc
{ "ok": true, "settings": { "proposal_cooldown_seconds": 180, "strategy_mode": "strict",
                            "auto_confirm_orders": false } }
```

### 1.6 `GET /api/preflight` — 运行前自检

```jsonc
{ "ok": true, "preflight": { "overall": "ok" | "failed", "checks": [ { "name": "...",
       "status": "ok|warn|fail", "message": "...", "severity": "info|warning|critical",
       "details": "...", "remediation": "..." } ] } }
```

### 1.7 `GET /api/export/state` — 导出完整账本（下载 JSON）

直接返回 `data/paper_state.json` 全文。

### 1.8 `GET /api/bench/status` — 策略实验室状态

```jsonc
{
  "ok": true,
  "bench": {
    "running": false,
    "interval_seconds": 300,
    "strategies": ["meanrev", "trend", "breakout", "funding", "combo"],
    "run_count": 0, "error_count": 0, "started_at": null, "last_run_at": null,
    "results": [ { "strategy_mode": "meanrev", "equity": 500.0, "trade_count": 0,
                   "win_rate_pct": 0.0, "net_pnl_usdt": 0.0,
                   "last_status": "wait", "last_reason": "..." } ]
  }
}
```

### 1.9 `GET /api/reviews` — 交易复盘（逐笔 + 归因）

```jsonc
{
  "ok": true,
  "reviews": [ { "trade_id": "tr_...", "strategy_mode": "combo", "setup_type": "...",
                 "plan_reason": "...", "entry_price": 76000.0, "exit_price": 74800.0,
                 "realized_pnl": 35.78, "reason": "take_profit",
                 "opened_at": "...", "closed_at": "...", "duration_seconds": 3600,
                 "plan_stop_loss": 77000.0, "plan_take_profits": [...],
                 "setup_checklist": { ... } } ],
  "strategy_breakdown": [ { "strategy_mode": "combo", "trades": 1, "wins": 1, "losses": 0,
                            "win_rate_pct": 100.0, "net_pnl_usdt": 35.78, "avg_pnl_usdt": 35.78 } ]
}
```

### 1.10 `GET /api/events` — SSE 实时事件流

`text/event-stream`，每条事件携带**完整状态快照**（同 `/api/status`）：

```
data: {"type": "status", "status": { ...完整状态... }}

```

- 触发：任何写操作完成、自动循环每轮、启停/熔断、Bench 每轮
- 兜底：无事件时每 2 秒发一次心跳（同一格式），保证连接存活
- 前端 `EventSource("/api/events")` 订阅，断线自动重连 + 降级轮询

### 1.11 `GET /api/backtest?interval=Min60&days=30` — 历史回测

用 MEXC 历史 K 线回放全部（或指定）策略，返回按净盈亏降序的排行。

| 参数 | 说明 | 合法值 |
|---|---|---|
| `interval` | K 线周期（默认 Min60） | `Min1/5/15/30/60`、`Hour4`、`Day1`、`Week1` |
| `days` | 回测天数（默认 30，上限 180） | 整数 |
| `modes` | 可选，逗号分隔的策略子集（默认全部） | 如 `combo,meanrev` |

- 后端拉取历史 K 线（startTime 分页）+ 回测结果均有 10 分钟 TTL 缓存
- 回测复用生产逻辑（`choose_short_setup` → `build_short_plan` → `execution.*`），与实盘行为一致
- 资金费率维度用当前 ticker 近似、周线维度用日线聚合近似（结果 `notes` 中标注）
- 每个结果含 `equity_curve`（抽样 120 点）与 `trades_detail`（逐笔回测交易，自带复盘字段）

```jsonc
{
  "ok": true, "command": "backtest", "interval": "Min60", "days": 30,
  "results": [
    { "ok": true, "strategy_mode": "combo", "signals": 5, "orders_placed": 15,
      "trades": 4, "wins": 3, "losses": 1, "win_rate_pct": 75.0,
      "net_pnl_usdt": 429.46, "gross_win_usdt": 465.1, "gross_loss_usdt": 36.4,
      "profit_factor": 12.78, "avg_pnl_usdt": 107.4, "final_equity": 929.46,
      "max_drawdown_pct": 16.9, "window": { "bars": 440, "price_change_pct": 4.2 },
      "equity_curve": [ { "time": 1234567890000, "equity": 500.0 }, "...（≤120 点）" ],
      "trades_detail": [ { "trade_id": "tr_...", "strategy_mode": "combo",
        "setup_type": "combo_confluence_short", "plan_reason": "...", "entry_price": 76000.0,
        "exit_price": 74800.0, "realized_pnl": 35.78, "reason": "take_profit",
        "opened_at": "...", "closed_at": "...", "plan_stop_loss": 77000.0,
        "plan_take_profits": [74500.0, 73000.0] } ],
      "notes": ["资金费率维度使用当前费率近似"] },
    { "ok": false, "strategy_mode": "xxx", "error": "..." }
  ]
}
```

> 提示：回测假设全自动连续交易，绝对收益数字偏高，应以**胜率/盈亏比/回撤的相对比较**为准。

### 1.12 `paper_bot.py backtest` — CLI 回测（等价端点）

```bash
python3 scripts/paper_bot.py backtest --interval Min60 --days 30 --modes combo,meanrev
```

参数：`--interval`（周期）、`--days`（默认 30）、`--modes`（逗号分隔子集）、`--balance/--risk-pct/--leverage`。不依赖账本文件；输出 JSON（裁剪曲线，保留统计）。

---

## 1.13 AI 学习导师端点

导师模块（DeepSeek **原生 Responses API** 驱动，苏格拉底式教学）。**API Key 只存本机 `data/tutor_config.json`（gitignore），任何响应都不返回完整 Key（仅掩码）。**

**模型**：自由填写任意字符串（cc-switch 风格，兼容自定义网关模型名）；默认 `deepseek-v4-flash`（DeepSeek Responses API 当前官方支持；`deepseek-v4-pro` 于 2026 年 8 月初加入）。后端请求走 `POST {base_url}/responses`（OpenAI Responses 格式：`instructions`=系统提示、`input`=对话消息数组，无状态 API 自带完整历史）。

| 路径 | 方法 | 说明 |
|---|---|---|
| `/api/tutor/config` | GET | 配置状态：`{configured, api_key_masked, model, base_url, session_count}` |
| `/api/tutor/config` | POST | 保存配置 `{api_key?, model?, base_url?}`（api_key 留空则保持原值）；返回配置状态 |
| `/api/tutor/chat` | POST | 对话 `{message, mode: "chat"\|"socratic", reset?}` → `{reply, session_count, ...}` |
| `/api/tutor/clear` | POST | 清空学习会话 |

**苏格拉底模式**：`reset=true`（或会话为空）时，导师注入教学指令并以**只问一个引导性问题**开场；随后多轮对话中导师评估回答并追问/纠正，最后总结。

**个性化上下文**：**每轮对话**都会动态刷新注入最新实操数据（实时行情/账户权益/持仓与未实现盈亏/挂单/最近 5 笔交易/策略归因/策略实验室战绩/回测 Top3）——模拟跑盘后的新结果即时可见，导师必须引用这些真实数字教学。

```jsonc
// POST /api/tutor/chat {"message": "为什么做空也要限价挂单？", "mode": "socratic"}
{
  "ok": true, "command": "tutor/chat", "mode": "socratic",
  "reply": "好问题。先想一下：如果市价卖出，你会以什么价格成交？这和『等价格来』的原则有什么关系？",
  "session_count": 3, "configured": true
}
```

---

## 2. POST 端点

统一入参 JSON body；响应含 `command` 字段标识。

### 2.1 交易操作

| 路径 | 请求体 | 响应要点 |
|---|---|---|
| `/api/init` | `{"balance": 500}` | 重置账户（旧账本自动备份）；返回 `{"ok": true, "state": {...}, "backup_path": "..."}` |
| `/api/scan` | `{"symbol":"BTCUSDT","side":"short","risk_pct":0.005,"leverage":3}` | tick + propose 一步完成；返回 `{"proposal": {status: placeable\|wait, ...}, "tick": {...}}` |
| `/api/propose` | `{"symbol":"BTCUSDT","side":"short","risk_pct":0.005,"leverage":3,"strategy_mode":"combo","force":false}` | 只出草案不推进成交；`force` 跳过冷却 |
| `/api/place` | `{"plan_id":"plan_..."}` | 确认挂单；返回 `{"order": {...}}`；草案不存在/已过期 → 400 |
| `/api/tick` | `{}` | 拉最新行情推进成交/止盈止损/清理过期；返回 `{"processed": true, "filled_orders": [...], "closed_positions": [...]}` |
| `/api/cancel` | `{"all": true}` 或 `{"plan_id":"...","order_id":"..."}` | 取消草案/挂单 |
| `/api/pause` | `{"reason":"..."}` | 暂停新草案生成 |
| `/api/resume` | `{}` | 恢复 |

### 2.2 设置

| 路径 | 请求体 | 说明 |
|---|---|---|
| `/api/settings` | `{"strategy_mode":"combo"}` / `{"proposal_cooldown_seconds":120}` / `{"auto_confirm_orders":true}` | 更新任意设置字段；返回 `{"ok":true,"settings":{...},"updated":["strategy_mode"]}` |

### 2.3 自检

| 路径 | 请求体 | 说明 |
|---|---|---|
| `/api/preflight` | `{"mode":"scan"}` | 运行前自检；`mode` ∈ `tick`/`scan` |

### 2.4 自动运行（AutoTick）

| 路径 | 请求体 | 说明 |
|---|---|---|
| `/api/auto/start` | `{"mode":"scan","interval_seconds":60,"max_consecutive_errors":3,"auto_confirm":true,"symbol":"BTCUSDT","side":"short","risk_pct":0.005,"leverage":3}` | 启动后台循环；已运行返回 `status:"already_running"` |
| `/api/auto/stop` | `{}` | 停止循环 |
| `/api/auto/reset` | `{}` | 重置熔断（`halted_at`/`halt_reason`/`consecutive_error_count` 清零） |

**auto_confirm 说明**：`true` 时 scan 产出 `placeable` 草案将自动挂单（机器人模式）；`false`（默认）只出草案。响应示例：

```jsonc
{ "ok": true, "command": "auto/start", "preflight": { ... },
  "auto_tick": { "running": true, "mode": "scan", "auto_confirm": true, "interval_seconds": 60 } }
```

### 2.5 策略实验室（Bench）

| 路径 | 请求体 | 说明 |
|---|---|---|
| `/api/bench/start` | `{"strategies":["meanrev","combo"],"interval_seconds":300}` | 启动多策略对比（每策略独立账本）；`strategies` 缺省用默认集 |
| `/api/bench/stop` | `{}` | 停止 |

---

## 3. 调用方注意事项

1. **前端约定**：`app.js` 用 `api(path, body)` 统一封装（自动抛错 + toast），K 线刷新走独立的静默 fetch（避免闪禁操作按钮）
2. **写操作会刷新状态**：完成后应重新拉 `/api/status` 或等 SSE 推送
3. **错误文案**：`error` 字段是面向用户的完整中文/英文说明，可直接展示
4. **认证**：仅本机开发允许免登录，公网通过启用认证的 HTTPS 反代访问。
5. **CLI 等价**：除 `/api/events`、`/api/klines`、`/api/export/state`、bench 外，多数端点与 CLI 子命令一一对应（见 README「CLI 命令参考」）
