# 数据模型文档（DATA MODEL）

> 面向接手的开发者。本文档描述系统全部持久化数据的结构、流转与迁移策略，包括主账本 `data/paper_state.json`、策略实验室账本 `data/bench/*.json` 与备份机制。数据字段以 `scripts/paper/state.py`、`execution.py`、`reporting.py` 为准。

---

## 1. 账本概览

主账本是一个 JSON 文件，默认路径 `data/paper_state.json`（可用 `--state-path` 或环境变量 `PAPER_BOT_STATE_PATH` 覆盖）。

- **写入**：原子写（先写 `.tmp` 再 `replace`），避免半截文件
- **并发**：相邻 `.lock` 文件 + `fcntl.flock` 排他锁，跨进程安全
- **时间**：全部为 UTC ISO-8601 字符串（`utc_now()`），如 `"2026-08-07T00:00:00Z"`
- **金额**：`cash_balance` / `equity` 等为浮点（round 到 4~8 位）；盈亏相关字段 round 到 8 位

### 1.1 顶层结构

```jsonc
{
  "version": 1,                        // 账本版本，migrate_state 依据
  "mode": "paper",                     // 固定 "paper"（模拟）
  "exchange": "mexc",
  "symbol_scope": ["BTCUSDT"],
  "created_at": "...",                 // UTC ISO
  "updated_at": "...",
  "initial_balance": 500.0,
  "cash_balance": 500.0,               // 现金（已实现盈亏结算后）
  "equity": 500.0,                     // 账户权益 = cash + 未实现盈亏
  "peak_equity": 500.0,                // 历史峰值（回撤计算用）
  "max_drawdown_pct": 0.0,             // 历史最大回撤（%）

  "positions": [],                     // 活跃持仓（见 §3）
  "open_orders": [],                   // 挂单（见 §3）
  "pending_plans": [],                 // 待确认草案（见 §3）
  "closed_trades": [],                 // 已平仓交易（见 §3，复盘数据源）
  "risk_events": [],                   // 风控事件日志
  "funding_snapshots": [],             // 资金费率快照
  "equity_snapshots": [],              // 权益快照（曲线图数据）

  "settings": { ... },                 // 见 §2

  "last_tick_at": null,
  "last_candle_time": null,            // 最近消费的 K 线时间（幂等依据）
  "last_processed_candle_time": null,
  "last_market_timestamp": null,

  "trading_paused": false,             // 暂停新草案
  "pause_reason": null,
  "paused_at": null,
  "resumed_at": null,

  "last_proposal_at": null,            // 最近提案时间（冷却计算）
  "last_proposal_status": null,        // "placeable" | "wait"
  "last_proposal_reason": null,
  "last_setup_checklist": null,        // 最近一次 checklist（UI 复用）

  "last_action": "initialized"         // 最近动作标签（日志/审计）
}
```

## 2. 设置（settings）

```jsonc
{
  "proposal_cooldown_seconds": 180,   // 出单冷却（默认 3 分钟，范围 60–3600）
  "strategy_mode": "strict",          // 10 选 1：strict/practice/meanrev/trend/breakout/
                                      //               grid/funding/volume/weekly/combo
  "auto_confirm_orders": false        // 机器人模式：scan 出单自动挂单（默认关，安全）
}
```

归一化规则（`normalize_settings`）：

- `proposal_cooldown_seconds` 非法 → 回退 180
- `strategy_mode` 非法 → 回退 `strict`
- `auto_confirm_orders` 接受 JSON 布尔，也接受字符串 `"true"/"1"/"yes"/"on"`（大小写不敏感）→ True，其余 → False

## 3. 核心对象

### 3.1 Plan（待确认草案，`pending_plans[]`）

由 `plan.py build_short_plan` 生成，是 **order 的蓝图**：

```jsonc
{
  "plan_id": "plan_...",
  "symbol": "BTCUSDT",
  "instrument": "BTC_USDT",
  "side": "short",
  "created_at": "...",
  "created_at_ms": 1234567890000,     // 幂等撮合用
  "created_candle_time": 1234567890000,
  "expires_at": "...",                 // 4 小时未确认自动失效（PLAN_EXPIRY_SECONDS）
  "status": "pending",
  "leverage": 3.0,
  "strategy_mode": "combo",
  "setup_type": "combo_confluence_short",
  "reason": "2 个因子共振（价格结构、资金费率），反抽区挂限价空。",
  "setup_checklist": { ... },          // 见 §4
  "entry_zone": [76000.0, 76400.0],    // 建议挂单区间
  "invalid_above": 78600.0,            // 失效上沿（突破此价放弃）
  "stop_loss": 77000.0,
  "take_profits": [74500.0, 73000.0],
  "risk_pct": 0.005,
  "risk_multiplier": 1.0,              // combo 共振倍数
  "max_loss_usdt": 2.31,
  "required_margin_usdt": 38.5,
  "entries": [                         // 分档挂单
    {
      "order_id": "ord_...",
      "price": 76000.0,
      "contracts": 3,
      "fee_rate": 0.0                  // MAKER_FEE_RATE（挂单吃 maker，0）
    }
  ]
}
```

### 3.2 Order（挂单，`open_orders[]`）

`command_place` 把 Plan 的 entries 展开为订单，并**携带复盘上下文**：

```jsonc
{
  "order_id": "ord_...",
  "plan_id": "plan_...",
  "created_at": "...",
  "created_at_ms": 1234567890000,
  "created_candle_time": 1234567890000,   // 撮合幂等：此前的 K 线不成交
  "expires_at": "...",
  "symbol": "BTCUSDT",
  "instrument": "BTC_USDT",
  "side": "short",
  "order_type": "limit",
  "price": 76000.0,                        // 挂单价
  "contracts": 3,
  "status": "open",                        // open | filled | canceled | expired
  "reduce_only": false,
  "stop_loss": 77000.0,
  "take_profits": [74500.0, 73000.0],
  "leverage": 3.0,
  "fee_rate": 0.0,
  // ── 复盘上下文（来自 Plan）──
  "strategy_mode": "combo",
  "setup_type": "combo_confluence_short",
  "plan_reason": "2 个因子共振…",
  "setup_checklist": { ... }
}
```

### 3.3 Position（持仓，`positions[]`）

`fill_entry_order` 在首笔成交时创建；**复盘上下文在此快照**（加仓只合并合约数，不覆盖）：

```jsonc
{
  "position_id": "pos_...",
  "plan_id": "plan_...",
  "opened_at": "...",
  "symbol": "BTCUSDT",
  "instrument": "BTC_USDT",
  "side": "short",
  "entry_price": 76000.0,               // 加仓后按合约加权
  "original_contracts": 3,
  "remaining_contracts": 3,
  "stop_loss": 77000.0,
  "take_profits": [74500.0, 73000.0],
  "leverage": 3.0,
  "fees_paid": 0.0,
  "realized_pnl": 0.0,                  // 部分平仓累计
  // ── 复盘上下文快照 ──
  "strategy_mode": "combo",
  "setup_type": "combo_confluence_short",
  "plan_reason": "2 个因子共振…",
  "setup_checklist": { ... }
}
```

### 3.4 Trade（已平仓交易，`closed_trades[]`）

`close_position` 生成——**复盘的最终数据源，完全自包含**：

```jsonc
{
  "trade_id": "tr_...",
  "position_id": "pos_...",
  "symbol": "BTCUSDT",
  "side": "short",
  "contracts": 3,
  "entry_price": 76000.0,               // 实际成交价
  "exit_price": 74800.0,                // 实际平仓价
  "gross_pnl": 36.0,                    // 毛盈亏（未扣费）
  "fee": 0.2244,                        // TAKER_FEE_RATE=0.0001 × 名义值
  "realized_pnl": 35.7756,              // 净盈亏（已入 cash_balance）
  "reason": "take_profit",              // take_profit | stop_loss | manual
  "closed_at": "...",
  // ── 复盘上下文（自持仓快照）──
  "strategy_mode": "combo",
  "setup_type": "combo_confluence_short",
  "plan_reason": "2 个因子共振…",
  "setup_checklist": { ... },
  "plan_stop_loss": 77000.0,            // 计划止损（可能 ≠ 实际触发价）
  "plan_take_profits": [74500.0, 73000.0],
  "opened_at": "..."                    // 持仓时长 = closed_at - opened_at
}
```

### 3.5 其他集合

- **risk_events[]**：`{event_id, type, message, created_at}`——日损锁定、熔断、暂停等
- **equity_snapshots[]**：`{time, equity}`——权益曲线数据点
- **funding_snapshots[]**：资金费率历史
- **backups/**：`{stem}.{yyyyMMdd_HHmmss}.{rand8}.json`，保留最近 20 份（`BACKUP_RETENTION_COUNT`）

## 4. Checklist（条件评估结构）

策略层输出、前端「为什么观望/差哪条」的数据源：

```jsonc
{
  "price": 76000.0,
  "flags": {
    "below_ma7": true,
    "below_ma14": true,
    "below_ma30": true,
    "below_breakout": false,
    "near_resistance": true,
    "not_strong_uptrend": true,
    "confluence": 2,                    // combo 专属：确认维度数
    "confluence_names": ["价格结构", "资金费率"]  // combo 专属
  },
  "checks": [
    { "label": "4h 非上升趋势", "passed": true },
    { "label": "价格在 MA14 下方", "passed": true },
    { "label": "8期均值费率 ≥ +0.05%", "passed": true, "detail": "当前 +0.06%" },
    { "label": "量比 < 0.7（缩量）", "passed": false, "detail": "当前 1.2" }
  ]
}
```

## 5. 策略实验室账本（data/bench/）

`BenchController` 为每个被选策略维护独立账本 `data/bench/{mode}.json`（如 `data/bench/combo.json`），结构与主账本完全一致（`initial_state`），仅在 `data/bench/` 目录下隔离：

- 自动 `init --balance 500`（`DEFAULT_BALANCE`）后循环 scan + auto_place
- 目录已加入 `.gitignore`，不入库
- `BENCH.snapshot().results[]` 从各账本聚合：`{strategy_mode, equity, trade_count, win_rate_pct, net_pnl_usdt, last_status, last_reason}`

## 6. 迁移策略（migrate_state）

新字段必须通过 `migrate_state` 的 `state.setdefault(key, default)` 补齐，保证旧账本无缝升级：

```python
def migrate_state(state):
    state.setdefault("version", 1)
    state.setdefault("positions", [])
    ...
    state_settings(state)          # settings 归一化（含新设置项默认值）
    ...
```

**规则**：禁止删除/重命名旧字段（除非显式迁移脚本）；只允许增补。这样 `git pull` 升级代码后，老账本直接可用。

## 7. 修改数据模型的清单

1. `state.initial_state` 加默认值
2. `state.migrate_state` 加 `setdefault`
3. 涉及 settings → `default_settings` + `normalize_settings`
4. 涉及复盘 → 链路 plan→order→position→trade 同步字段
5. 测试：`tests/test_paper_bot.py` 补迁移/默认值用例
6. 同步本文档 §1–§4 与 `docs/CHANGELOG.md`
