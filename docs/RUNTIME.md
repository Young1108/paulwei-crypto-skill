# 后台运行逻辑文档（RUNTIME）

> 面向接手的开发者与运维者。本文档回答两个核心问题：**后台到底在跑什么、怎么判断执行**，以及**当前系统是否需要 Agent（智能代理）**。读完本文档，你应该能回答"系统在什么情况下会做什么、为什么"。

---

## 1. 运行形态总览

`paper_server.py` 是一个常驻进程，内部有 **1 个主服务 + 2 个可选后台线程 + N 个请求/连接线程**：

```
┌────────────────────────────── paper_server 进程 ──────────────────────────────┐
│                                                                              │
│  主线程：ThreadingHTTPServer（端口 8787）                                     │
│    ├─ 每请求一线程（HTTP 请求处理）                                            │
│    ├─ SSE 连接线程（每连接一个，2s 心跳循环）                                   │
│    │                                                                         │
│  ┌─ AutoTickController 线程（可选）──┐    ┌─ BenchController 线程（可选）───┐   │
│  │  自动运行循环（默认 60s 一轮）      │    │  策略对比循环（默认 300s 一轮）   │   │
│  │  tick/scan 模式 + 机器人模式       │    │  每策略独立账本并行扫描           │   │
│  └───────────────────────────────┘    └───────────────────────────────┘   │
│                                                                              │
│  共享：PAPER_OPERATION_LOCK（进程内写锁）+ 账本 fcntl 文件锁（跨进程）          │
│  通知：任何写操作/每轮循环 → notify_state_changed() → SSE 即时推送             │
└──────────────────────────────────────────────────────────────────────────────┘
```

| 运行体 | 触发方式 | 职责 |
|---|---|---|
| HTTP 主线程 | 服务启动 | 路由分发、静态托管 |
| 请求线程 | 每次 HTTP 请求 | 执行对应 command（写操作加锁） |
| SSE 连接线程 | 前端订阅 `/api/events` | 状态变更推送 + 2s 心跳 |
| AutoTick 线程 | `/api/auto/start` | 定时推进成交 + 尝试出单（+ 可自动挂单） |
| Bench 线程 | `/api/bench/start` | 多策略独立账本对比 |

---

## 2. 出单判断链路（怎么判断执行）

任何"是否生成新交易计划"的请求（手动 `propose`/`scan`，或自动循环的 scan 轮）都走同一条**硬性门槛链**。按顺序逐级检查，**任一关卡不通过即返回观望，不会进入下一级**：

```
请求生成计划（手动 或 自动 scan 轮）
  │
  ├─[关卡1] 手动暂停？ ──────────────► 是 → status=paused（tick 仍可管理已有挂单）
  │
  ├─[关卡2] 日内亏损 ≥2% 锁定？ ─────► 是 → status=risk_locked（风控冻结，当日不再出单）
  │
  ├─[关卡3] 已有持仓/挂单/草案？ ────► 是 → status=wait（v1 单方向，不叠加）
  │
  ├─[关卡4] 冷却期？ ────────────────► 是 → status=cooldown（防连点/防频繁拉行情）
  │
  ├─[关卡5] 拉行情 → run_analyze()
  │         └─ 市场结构分析（价格/均线/压力支撑/4h结构/费率/量能/周线）
  │
  ├─[关卡6] 策略判断（当前模式 10 选 1）
  │         └─ choose_short_setup(analysis, mode)
  │             ├─ placeable（附 entry_zone/checklist）──► 生成草案（pending_plans）
  │             └─ wait（附 reason + 差哪条 checklist）
  │
  └─[关卡7] 草案去向
              ├─ 手动模式：等你点「确认为模拟挂单」（4h 过期）
              └─ 机器人模式（auto_confirm）：自动挂单 → open_orders
```

### 2.1 各关卡判断细节

| 关卡 | 判断函数 | 具体规则 | 状态值 |
|---|---|---|---|
| 1 暂停 | `control.pause_trading` / `state.trading_paused` | 手动暂停新草案；`tick` 不受影响 | `paused` |
| 2 日损锁定 | `control.is_risk_locked` | 当日已实现亏损达 2% 权益（`DAILY_LOSS_LOCK_PCT=0.02`） | `risk_locked` |
| 3 单方向 | `control.active_position/active_entry_orders/active_pending_plans` | 三者任一存在即不再开新方向（v1 设计） | `wait` |
| 4 冷却 | `control.proposal_cooldown_remaining` | 出单后 3min / 观望后 10s（practice 类 0s）；`force` 跳过 | `cooldown` |
| 6 策略 | `strategies.choose_short_setup` | 当前模式专属入场条件（阈值见 ARCHITECTURE §3.3） | `placeable` / `wait` |

### 2.2 自动循环一轮（AutoTickController.tick_once）的完整流程

```python
每 interval_seconds（默认 60s）执行一次：
  1. 加 PAPER_OPERATION_LOCK（与 HTTP 请求互斥）
  2. mode == "tick"  → command_tick：拉最新行情，推进成交/止盈止损/清理过期
     mode == "scan"  → command_scan：tick + propose（走 §2 判断链）
                        + auto_confirm 开启时：status==placeable 且有计划 → 自动挂单
  3. 成功 → 更新统计（tick_count/最后状态），notify_state_changed() 推送
     异常 → 记录错误；连续错误 ≥ max_consecutive_errors（默认 3）→ 熔断停机
  4. 可中断睡眠：_stop_event.wait(interval)（stop 立即唤醒退出）
```

### 2.3 熔断（自动停机保护）

| 触发 | 结果 | 恢复 |
|---|---|---|
| 连续 ≥3 次循环抛异常 | `halted_at` + `halt_reason` 记录，线程退出 | `/api/auto/reset` 或前端「重置熔断」 |
| 手动停止 | `stopped_at` 记录，线程退出 | `/api/auto/start` 重新启动 |
| 紧急停止 | stop + cancel all（草案与挂单全清） | 手动重新配置 |

### 2.4 机器人模式（全自动闭环）

`auto_confirm_orders=true`（默认**关闭**，必须显式开启）时，自动循环的 scan 轮在出单后**立即自动挂单**：

```
scan 轮 → 关卡 1-6 全过 → 生成草案 → 自动 command_place → open_orders
       → 下一轮 tick 推进成交 → 止盈止损 → 平仓 → closed_trades
```

形成「自动出单 → 自动挂单 → 自动止盈止损 → 自动风控暂停」的完整无人值守闭环。关闭时行为与手动完全一致（只出草案等你确认）。

---

## 3. 是否需要 Agent？

### 3.1 结论：当前不需要 Agent，也**不建议引入**

"Agent"在这里指**自主决策智能体**（如 LLM 驱动的判断代理：让模型看行情图/新闻做交易决策）。当前系统的所有判断都是**确定性规则引擎**：

| 判断 | 谁来决策 | 确定性 |
|---|---|---|
| 是否出单 | 策略阈值 + 风控门槛（§2） | ✅ 同一行情输入 → 同一输出 |
| 挂多高 | `plan.py` 按 ATR/区间计算 | ✅ 可复现 |
| 止损止盈 | 计划固定值 | ✅ 可复现 |
| 仓位大小 | 风险比例 × 共振倍数 | ✅ 可复现 |
| 是否暂停 | 日损/熔断硬规则 | ✅ 可复现 |

**确定性是本项目的根基**：

1. **可回测**：86 个测试断言具体输出；策略战绩可归因（复盘面板）
2. **可审计**：任何一笔交易的"当时为什么出单"都能从 checklist 快照回溯
3. **可信任**：模拟机器人自动跑 24h 不依赖外部 API（LLM）可用性与成本
4. **符合 Paul Wei 风格**：他的方法本身就是规则化的（限价、小仓位、明确失效条件）

### 3.2 什么情况下才需要 Agent

| 场景 | 说明 | 当前替代方案 |
|---|---|---|
| 行情叙事解读 | 理解新闻/宏观事件对走势的影响 | ❌ 无（结构分析足够） |
| 非结构化信息 | 推特/新闻情绪、链上数据 | ❌ 无 |
| 主观风险偏好 | "今天行情难做，少开仓" | 冷却/暂停（手动） |
| 复盘解释生成 | 用自然语言总结交易得失 | 复盘面板结构化数据 |

如果未来要做**阶段 5 学习模块**（信号讲解、复盘报告），正确姿势是：**Agent 只做"解释层"**——读取已确定的交易/checklist 数据，生成自然语言讲解，**绝不参与出单决策**（出单仍走规则引擎）。这样既获得 AI 的学习价值，又不破坏确定性与风控。

### 3.3 若引入 Agent 的架构位（未来）

```
规则引擎（决策）            Agent（解释，只读）
  choose_short_setup    →  读取 plan/checklist
  风控门槛               →  读取 trade/risk_events
       │                       │
       └──► 不依赖 Agent 输出 ◄──┘   ← Agent 故障不影响交易执行
```

**原则**：交易执行路径（规则引擎）与解释路径（Agent）完全隔离；Agent 无权限写账本、无权限下单。

---

## 4. 多策略并行（Bench）的运行逻辑

```
/api/bench/start {strategies: ["meanrev", "combo"]}
  │
  ├─ 为每个策略建独立账本 data/bench/{mode}.json（不存在则 init 500U）
  ├─ 循环（默认 300s 一轮）：
  │    └─ 每个策略独立执行：scan → 可挂单则自动挂单（等价机器人模式）
  │       单策略异常只记录，不影响其他
  └─ /api/bench/stop 停止；results 聚合展示（权益/交易/胜率/净盈亏/上次信号）
```

Bench 与 AutoTick 是**两套独立线程/账本**：Bench 给策略之间做横向对比（同一行情下谁更会出单），AutoTick 给主账户做实战闭环。

---

## 5. 判断执行速查表

| 问题 | 答案 |
|---|---|
| 什么时候会出单？ | 关卡 1-6 全过（暂停/日损/单方向/冷却都通过 + 策略判 placeable） |
| 什么时候自动挂单？ | `auto_confirm_orders=true` 且 scan 轮出单 |
| 什么时候停？ | 手动 stop / 紧急停止 / 连续 3 次错误熔断 / 日损 2% 锁定（只锁新单，已有持仓仍管理） |
| 什么时候什么也不做？ | 关卡 1-4 任一命中（观望/冷却/暂停/锁仓） |
| 持仓/挂单谁管理？ | 每轮 tick（手动或自动）推进成交与止盈止损 |
| 需要 Agent 吗？ | **不需要**；出单是确定性规则，Agent 只适合未来做解释层 |

---

*配套阅读：架构与数据流见 [ARCHITECTURE.md](ARCHITECTURE.md)；技术选型见 [TECH_DECISIONS.md](TECH_DECISIONS.md)。*
