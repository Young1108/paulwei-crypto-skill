# 架构设计文档（ARCHITECTURE）

> 面向接手的开发者。本文档描述 paulwei-crypto-skill 的完整软件架构：分层设计、模块职责、运行时行为、关键设计决策与扩展指南。读完本文档，你应该能独立理解系统如何工作、如何修改、如何扩展。

---

## 1. 系统概览

这是一个 **纯本地、零真实资金** 的 BTC 永续合约 **模拟交易机器人**：

- **数据入口**：MEXC 合约公共 API（`contract.mexc.com`，无需 API Key）+ 本地结构分析脚本 `scripts/analyze.py`
- **交易引擎**：Python 包 `scripts/paper/`（约 3200 行，18 个模块）——策略判断、计划生成、限价撮合、风控、复盘沉淀全部在这里
- **两个入口**：CLI（`scripts/paper_bot.py`）与本地 Web 控制台（`scripts/paper_server.py` + `web/` 原生前端）
- **运行形态**：单机、单用户、单进程（含自动循环后台线程）；macOS 可用 launchd 常驻

```
┌───────────────────────────────────────────────────────────────┐
│                        外部世界（只读）                          │
│   MEXC 合约行情/K线（公共 API）          analyze.py 结构分析     │
└───────────────┬───────────────────────────────┬───────────────┘
                │ HTTP（本机或 nginx 反代）         │ subprocess
┌───────────────▼───────────────┐   ┌────────────▼──────────────┐
│   paper_server.py（Web 层）     │   │  paper_bot.py（CLI 门面）   │
│  · HTTP API（~25 端点）         │   │  · 12 个子命令              │
│  · 静态前端托管（web/）          │   │                            │
│  · AutoTick 自动循环线程         │──▶│  paper 包（交易引擎）       │
│  · Bench 策略对比线程            │   │  · 策略/计划/执行/风控/复盘  │
│  · SSE 事件流                   │   │                            │
└───────────────────────────────┘   └────────────┬──────────────┘
                                                 │ 读写（fcntl 文件锁）
                                        ┌────────▼──────────────┐
                                        │  data/paper_state.json │
                                        │  本地模拟账本（不入库）   │
                                        └───────────────────────┘
```

### 1.1 设计原则（为什么这么建）

| 原则 | 落地方式 |
|---|---|
| **零第三方依赖** | 后端只用 Python 标准库（`http.server` / `fcntl` / `urllib` / `argparse`），前端原生 HTML/CSS/JS + 手绘 canvas。`git clone` 后直接跑 |
| **风控优先** | 单笔风险 0.5%~1.0% 硬上限、杠杆 ≤3x、日损 2% 锁定、K 线幂等撮合——所有策略共享同一套风控内核 |
| **不追价** | 所有建仓都是**限价挂单**（挂单价 ≥ 现价），等价格来成交，绝不市价追单 |
| **数据自包含** | 交易记录携带完整策略上下文（模式/形态/理由/checklist/计划价），计划被清理也能完整复盘 |
| **分层单向依赖** | 依赖严格自上而下，无循环引用；每层职责单一，可独立测试 |
| **兼容门面** | `paper_bot.py` 对外 re-export 整个包，历史调用方（测试/服务/CLI/文档）零改动 |

---

## 2. 分层架构与模块职责

### 2.1 目录结构

```
scripts/
├── paper/                          # ★ 交易引擎包（核心，3210 行）
│   ├── __init__.py                 # 聚合导出公共 API
│   ├── constants.py                # 全部常量 + PaperBotError（唯一异常类型）
│   ├── utils.py                    # 时间/格式化/校验/数学 helper
│   ├── state.py                    # 账本：加载/保存/迁移/初始化/文件锁/备份
│   ├── control.py                  # 风控与交易控制：冷却/暂停/取消/日损锁定
│   ├── market.py                   # 行情：MEXC ticker/K线 + analyze 调用 + TTL 缓存
│   ├── checklist.py                # 做空条件结构化评估
│   ├── strategies/                 # 策略子包（10 种模式）
│   │   ├── __init__.py             # 策略注册表 + choose_short_setup 分发
│   │   ├── base.py                 # 公共构件：checklist 组装 / payload 构造
│   │   ├── classic.py              # strict / practice
│   │   ├── price.py                # meanrev / trend / breakout / grid
│   │   ├── factors.py              # funding / volume / weekly
│   │   └── combo.py                # 多因子共振 + 共振强度联动仓位
│   ├── plan.py                     # 计划构建：分档/止损止盈/仓位计算
│   ├── execution.py                # 撮合：成交/止盈止损/权益快照
│   ├── reporting.py                # 报表：绩效/风控/状态载荷/复盘/归因
│   ├── backtest.py                 # 历史回测引擎（K 线分页拉取 + 复用生产撮合逻辑）
│   ├── tutor.py                    # AI 学习导师（DeepSeek 苏格拉底式教学，配置/会话本地化）
│   ├── preflight.py                # 运行前自检
│   ├── commands.py                 # CLI 子命令实现（12 个 command_*）
│   └── cli.py                      # argparse 命令行入口
├── paper_bot.py                    # 兼容门面（from paper import * + main）
├── paper_server.py                 # Web 服务：HTTP API + 静态前端 + 自动循环 + SSE + Bench + 回测 + 导师
├── analyze.py                      # 市场结构分析（独立脚本，行情竞速）
└── calibrate_short_setup.py        # 策略标定脚本（离线）

web/                                # 前端控制台（原生，零依赖）
├── index.html                      # 页面结构（终端面板/操作/计划/持仓/绩效/回测/复盘…）
├── styles.css                      # 设计 token + 全部样式（响应式）
└── app.js                          # 交互逻辑（渲染/SSE/轮询/K线 canvas/回测）

tests/                              # unittest 测试套件（112 用例）
├── test_paper_bot.py               # 引擎层测试（含回测引擎）
└── test_paper_server.py            # 服务层测试（AutoTick/Bench 等）
```

### 2.2 分层职责表（自底向上）

| 层 | 模块 | 职责 | 依赖 |
|---|---|---|---|
| **基础层** | `constants` | 全部常量、路径解析、`PaperBotError` | 标准库 |
| | `utils` | `utc_now`、`round_price`、`validate_*`、合约/名义值换算 | constants |
| | `state` | 账本读写、`migrate_state` 迁移、fcntl 文件锁、备份/裁剪、设置归一化 | constants, utils |
| **数据层** | `market` | MEXC ticker / 多周期 K 线（TTL 缓存）、调 `analyze.py` 拿结构分析、行情时效判定 | constants, utils |
| **风控层** | `control` | 提案冷却、暂停/恢复、取消计划/挂单、日损 2% 锁定、活跃持仓查询 | constants, utils, state |
| **策略层** | `checklist` | 做空条件逐条评估，输出结构化 checklist（前端显示差哪条） | constants |
| | `strategies/` | 10 种策略的入场判断（见 §3） | base, constants |
| **计划层** | `plan` | 策略信号 → 分档限价计划（entries/止损/止盈/保证金/最大亏损） | constants, state, utils, strategies |
| **执行层** | `execution` | K 线撮合（幂等）、加仓合并、止盈止损、权益快照、复盘字段沉淀 | constants, control, utils |
| **报表层** | `reporting` | 绩效统计、风控摘要、状态载荷、交易复盘、策略归因 | constants, control, execution, market, state |
| **回测层** | `backtest` | 历史 K 线分页拉取、analysis 轻量构造、复用生产撮合逻辑跑全策略回测 | constants, control, execution, market, plan, state |
| **接口层** | `commands` | 12 个 CLI 子命令（`command_init` … `command_status`），含文件锁与事务语义 | 以上全部 |
| | `cli` | argparse 入口，子命令参数定义 | commands |
| | `paper_server` | HTTP 路由、静态托管、`AutoTickController`、`BenchController`、SSE 事件流 | paper 包 |

**依赖规则**：接口层 → 报表/执行 → 计划 → 策略 → 风控 → 数据 → 基础。禁止反向引用；新增模块只允许依赖下层模块。

### 2.3 兼容门面

`scripts/paper_bot.py` 全文约 20 行：

```python
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))   # 使 `import paper` 可用
from paper import *                                        # re-export 全部公共 API
from paper.cli import main

if __name__ == "__main__":
    raise SystemExit(main())
```

所有外部调用方（`tests/`、`paper_server.py`、CLI 命令、文档示例）都通过 `import paper_bot` 或直接运行该脚本，**与包拆分前完全兼容**。

---

## 3. 策略体系

### 3.1 统一约束（所有策略共享）

- 只做 **BTC 做空**（`SUPPORTED_SYMBOL = "BTCUSDT"`）
- 只生成 **限价挂单**，且挂单价 ≥ 现价（保证不立即成交、不追价）
- 单笔风险 0.5%（`STANDARD_RISK_PCT`），上限 1%（`MAX_RISK_PCT`），杠杆 ≤ 3x
- 日损 2% 锁定后停止生成新计划
- 输出统一结构：`{status: placeable|wait, setup_checklist, entry_zone, reason, ...}`

### 3.2 策略注册与分发

`strategies/__init__.py` 维护注册表并按模式分发：

```python
# 伪代码
STRATEGY_REGISTRY = {
    "strict":  _setup_classic,  "practice": _setup_classic,
    "meanrev": _setup_meanrev,  "trend":    _setup_trend,
    "breakout": _setup_breakout, "grid":     _setup_grid,
    "funding": _setup_funding,   "volume":   _setup_volume,
    "weekly":  _setup_weekly,    "combo":    _setup_combo,
}

def choose_short_setup(analysis, mode=DEFAULT_STRATEGY_MODE):
    mode = validate_strategy_mode(mode)
    return STRATEGY_REGISTRY[mode](analysis, mode)
```

新增策略 = 写一个 `_setup_xxx(analysis, mode)` 函数 + 注册一行 + 补常量 + 加测试，**不需要改任何调用方**（详见 §7.1）。

### 3.3 三类策略与关键阈值

| 类别 | 模式 | 核心触发条件 | 关键阈值（constants.py） |
|---|---|---|---|
| 价格结构 | `strict` | 破位/双均线弱势/4h 下降/近压力区综合确认 | 标定自 Paul Wei 实盘 |
| | `practice` | 放宽确认，练流程 | 更宽，计划标注 practice |
| | `meanrev` | MA7 偏离 ≥ +2%（短线超买）且 4h 非上升 | 2.0% |
| | `trend` | 双均线下方 + 4h 下降 + 距 MA7 ≤1.5% | `TREND_PULLBACK_MAX_PCT=1.5` |
| | `breakout` | 临近（≤1%）或跌破 30 日低点 | `BREAKOUT_PROXIMITY_PCT=1.0` |
| | `grid` | 4h 震荡 + 30 日区间 ≥4% | `GRID_MIN_RANGE_PCT=4.0`（practice 级） |
| 独立因子 | `funding` | 8 期均值费率 ≥ +0.05% 过热 + 价格承压 | `FUNDING_OVERHEAT_AVG_PCT=0.05` |
| | `volume` | 量比 < 0.7 缩量 + 反弹至均线压力 | `VOLUME_SHRINK_RATIO=0.7` |
| | `weekly` | 周线下降 + 日线弱势（MA14 下方偏离 ≤1%） | 1.0% |
| 组合 | `combo` | 价格结构/费率/量能/周线 4 维 **≥2 维确认** | `COMBO_MIN_CONFLUENCE=2` |

### 3.4 combo 共振强度联动仓位

`COMBO_RISK_MULTIPLIERS = {2: 1.0, 3: 1.5, 4: 2.0}`，在 `build_short_plan` 中：

```python
effective_risk_pct = min(risk_pct * multiplier, MAX_RISK_PCT)   # 1% 硬上限
```

| 共振因子数 | 风险比例 | 500U 账户最大模拟亏损 |
|---|---|---|
| 2 | 0.5% | ≈2.31 U |
| 3 | 0.75% | ≈3.47 U |
| 4 | 1.0%（顶格） | ≈4.62 U |

4h 强上升趋势是**硬过滤**：即使 4 维全确认也不逆势做空。

---

## 4. 运行时架构

`paper_server.py` 是常驻进程，包含三类并发体：

### 4.1 主线程：HTTP 服务

`ThreadingHTTPServer` + `PaperRequestHandler(BaseHTTPRequestHandler)`：

- 每个请求一个线程；写操作通过全局 `PAPER_OPERATION_LOCK`（`threading.RLock`）+ 账本文件锁（`fcntl.flock`）保证**跨线程/跨进程原子性**
- 统一响应格式：`{"ok": bool, "command": "...", ...}`；业务异常返回 400 带 `error` 字段
- 静态文件从 `web/` 实时读磁盘——**前端改动无需重启服务**

```python
def run_paper_command(func, args):
    path = paper_bot.state_path_from_args(args)
    with PAPER_OPERATION_LOCK:
        with paper_bot.state_file_lock(path):
            result = func(args)
    notify_state_changed()        # 写操作完成后置位 SSE 事件
    return result
```

### 4.2 AutoTickController：自动运行线程

- 后台线程按 `interval_seconds`（默认 60s，范围 5–3600）循环执行 `tick_once()`
- `mode="tick"`：只推进成交/止盈止损；`mode="scan"`：tick + 尝试出计划
- **`auto_confirm=True`（机器人模式）**：scan 产出 `placeable` 草案时自动调 `command_place` 挂单（`auto_place_if_placeable`），形成「自动出单 → 自动挂单 → 自动止盈止损 → 自动风控暂停」闭环
- **熔断**：连续错误 ≥ `max_consecutive_errors`（默认 3）自动停机，`halt_reason` 记录原因
- 线程安全：状态字段全在 `self._lock` 下读写；循环用 `self._stop_event.wait(interval)` 实现可中断睡眠
- 每轮结束、启停、熔断都会 `notify_state_changed()` 触发 SSE 推送

### 4.3 BenchController：策略实验室

- 为每个被选中的策略维护**独立模拟账本** `data/bench/{mode}.json`（gitignore，不入库）
- 每个策略独立跑「init 500U → scan → auto_place_if_placeable」，互不影响（单策略失败仅记录）
- 默认策略集 `["meanrev", "trend", "breakout", "funding", "combo"]`，默认间隔 300s
- 输出 `results[]`：权益、交易数、胜率、净盈亏、上次信号状态/原因——前端对比表格的数据源
- 直接为策略归因（阶段 4）提供跨策略对照数据

### 4.4 SSE 事件流（/api/events）

零依赖实现实时推送（SSE 是 HTTP 标准，不需要 WebSocket 库）：

```
状态变更（写操作 / 自动循环 / Bench）→ _state_dirty.set()
                                        ↓
  每个 SSE 连接线程：_state_dirty.wait(2.0)  →  推送完整 status JSON
                              ↑                     （2s 心跳兜底）
                       循环，直到连接断开
```

- 事件格式：`data: {"type": "status", "status": {...完整状态快照...}}\n\n`
- 前端 `EventSource` 订阅；**断线自动降级**为 15s 轮询，EventSource 自动重连后恢复推送
- 连接线程在请求结束时自然退出（HTTP/1.1 连接保持期间持续输出）

### 4.5 前端架构（web/）

原生三件套，模块化程度通过函数划分实现：

| 职责 | 函数（app.js） |
|---|---|
| 基础设施 | `api()` 统一请求/错误/toast、`toast()`、`log()`、`bindLoading()` 按钮级 loading |
| 状态渲染 | `renderStatus()`（总入口）、`renderDataLine/renderPauseStatus/renderAutoStatus`、`renderChecklist()` |
| 实时链路 | SSE `EventSource` 订阅 + `refreshStatus()` 轮询兜底 + 连接胶囊倒计时 |
| K 线（双层 canvas） | `renderKlineChart()`（静态层：蜡烛/MA/成交量/标记线）+ `renderKlineCursor()`（光标层：十字线/OHLC 面板） |
| 周期切换 | `fetchKlines(showLoading)` + 请求序号 `klineRequestSeq` 防竞态 + 后端 TTL 缓存预热 |
| 面板渲染 | `renderSimplePlan/renderPosition/renderOrder/renderPerformance/renderRiskSummary/renderTrades/renderEquityCurve/renderBackups` + 复盘/bench 渲染 |
| 操作绑定 | 各按钮 `bindLoading` → API 调用 → `refreshStatus` |

**关键机制**：

1. **双层 canvas**：`klineCanvas`（静态）+ `klineOverlay`（光标层，绝对定位覆盖）。鼠标移动只重绘光标层，数据更新才重绘静态层——高频悬停零卡顿
2. **K 线响应优化**：后端 15s TTL 缓存（`market._kline_cache`，`threading.Lock` 保护，fixture 模式跳过）+ 前端点击立即重绘旧数据 + 请求序号丢弃过期响应 + 启动预热常用周期
3. **不干扰操作**：K 线刷新走独立静默通道（不经 `api()`），不会像状态刷新那样闪禁操作按钮
4. **主题一致性**：涨绿跌红（中国习惯），`tabular-nums` 防数字跳动，动画 ≤160ms，支持 `prefers-reduced-motion`

---

## 5. 核心数据流

### 5.1 一次完整的做空交易生命周期

```
scan / auto 循环
   │
   ▼
analyze.py（子进程）──► analysis：price/ma/levels/structure_4h/funding/volume/weekly
   │
   ▼
choose_short_setup(analysis, mode)          ── 策略层：10 模式分发
   │  placeable（含 entry_zone/checklist）
   ▼
build_short_plan(state, analysis, risk, lev) ── 计划层：分档限价 entries、止损止盈、
   │                                                 保证金、max_loss、risk_multiplier
   ▼
pending_plans[plan]                          ── 待确认草案（4h 过期）
   │  ① 人工「确认为模拟挂单」 或 ② auto_confirm 自动确认
   ▼
open_orders[order]                           ── 挂单（order 携带复盘上下文：
   │                                                 strategy_mode/setup_type/plan_reason/checklist）
   ▼
tick（新 K 线）→ fill_entry_order ────────── 执行层：candle.high ≥ order.price 成交
   │  复盘上下文快照进 position（首次建仓复制，加仓合并保留）
   ▼
process_exits ── 止盈 / 止损 / 手动平仓
   │
   ▼
closed_trades[trade] ── 交易记录（自包含全部复盘字段）
   │
   ▼
reporting.trade_reviews / strategy_breakdown ── 复盘面板 & 策略归因
```

### 5.2 复盘数据链路（数据自包含设计）

```
plan ──▶ order ──▶ position ──▶ trade
 strategy_mode    strategy_mode    strategy_mode
 setup_type       setup_type       setup_type
 plan_reason      plan_reason      plan_reason
 setup_checklist  setup_checklist  setup_checklist
 stop_loss        stop_loss        plan_stop_loss
 take_profits     take_profits     plan_take_profits
                                  + opened_at / closed_at / 实际成交价
```

每个环节都**复制**（不是引用）上下文，所以即使 `pending_plans` 被清理，任何一笔历史交易仍可完整回溯「当时为什么出单、过了哪几条条件、计划价是多少」。

### 5.3 撮合规则

- **限价空单成交**：`candle.high >= order.price`（当根 K 线最高价触及挂单价）
- **幂等**：`order.created_candle_time` 之前的 K 线不重复撮合；已成交订单改 `status=filled` 不再参与
- **止盈止损**：`process_exits` 每根新 K 线检查，触发即平对应合约
- **加仓**：同方向第二笔挂单成交时合并进同一持仓（`entry_price` 按合约数加权）

---

## 6. 关键设计决策（ADR）

> 完整的技术选型论证（SSE vs WebSocket、http.server vs FastAPI、REST vs 行情流等）与迁移触发条件见 [TECH_DECISIONS.md](TECH_DECISIONS.md)；后台判断执行逻辑见 [RUNTIME.md](RUNTIME.md)。下表是决策速览：

| 决策 | 选择 | 理由 | 代价 / 缓解 |
|---|---|---|---|
| 依赖策略 | 纯标准库 + 原生前端 | 零安装即用、单文件可审、`npx skills add` 后直接跑 | 无类型提示 → 靠 86 用例兜底 |
| Web 框架 | `http.server` 而非 FastAPI | 单用户本地、~25 端点、无需 async；迁移成本已被分层包压低 | 需要公网/WebSocket 时再迁（业务层零改动） |
| 实时推送 | SSE 而非 WebSocket | 标准 HTTP、EventSource 自动重连、零依赖 | 单向推送够用；断线自动降级轮询 |
| 账本并发 | `fcntl.flock` 文件锁 + 进程内 RLock | 跨进程安全（CLI 与服务可同时用）、崩溃不残留锁 | 单机文件锁，不适配多机 |
| 数据持久化 | 单 JSON 文件 + 原子写（tmp+replace）+ 备份 | 可读可审、gitignore、备份/回滚简单 | 大账本性能受限（当前规模无感） |
| 前端图表 | 手绘 canvas 双层 | 零依赖、完全可控、性能好 | 功能需自研（交互已补齐） |
| K 线数据 | MEXC 直连 + 15s TTL 缓存 | 秒开切换、避免打爆公共 API | 最多 15s 陈旧，可接受 |
| 策略扩展 | 注册表分发 | 加策略不改调用方 | 需遵守统一 payload 契约 |
| 错误处理 | 唯一 `PaperBotError` + HTTP 400 | 调用方分支简单 | 区分度靠 message |

---

## 7. 扩展指南

### 7.1 新增一个策略（4 步）

1. **写函数**：在 `scripts/paper/strategies/` 的合适文件（或新文件）中实现 `_setup_xxx(analysis, mode)`：
   - 返回统一 payload：placeable 用 `base._placeable_payload(...)`，观望用 `base._wait_payload(...)`
   - 只依赖 `analysis` 字典字段（字段清单见 `analyze.py` 输出）与 `constants.py`
2. **注册**：`strategies/__init__.py` 的 `STRATEGY_REGISTRY` 加一行；`constants.STRATEGY_MODES` 与 `STRATEGY_MODE_LABELS` 加模式
3. **加阈值常量**：新阈值放 `constants.py`，不要散落在策略函数里
4. **补测试**：在 `tests/test_paper_bot.py` 用 `_strategy_analysis(**overrides)` 构造行情，覆盖 placeable / wait 两条路径；`combo` 若被新因子扩展需同步 `COMBO_*` 阈值

前端会自动出现新卡片（如果添加了 `STRATEGY_MODE_TEXT` 文案与 HTML radio）；若要隐藏到高级设置，更新 `web/index.html` 的 `strategyModeSelect`。

### 7.2 新增一个 HTTP API

1. 在 `paper/commands.py` 写 `command_xxx(args)`（带文件锁语义）
2. `paper_server.py` 的 `do_GET` / `do_POST` 加路由分支，复用 `run_paper_command` 保证锁与 SSE 通知
3. `web/app.js` 用 `api("/api/xxx", {...})` 调用并渲染
4. 同步本文档、`docs/API.md`、`README.md` API 表

### 7.3 修改数据模型

- `state.initial_state` 定义新字段默认值，`migrate_state` 提供旧账本迁移（`setdefault`），保证老账本无缝升级
- 敏感/大体积数据不要进账本；运行数据放 `data/`（gitignore），静态配置放 `references/`

### 7.4 提交与文档同步

- 提交遵循 [CONTRIBUTING.md](../CONTRIBUTING.md) 的 Conventional Commits 规范
- **改了架构/数据/API/部署行为，必须同步**：`docs/ARCHITECTURE.md`、`docs/DATA_MODEL.md`、`docs/API.md`、`docs/DEPLOYMENT.md`，并在 `docs/CHANGELOG.md` 追加一条

---

## 8. 已知边界与演进方向

**边界**
- 不执行真实交易、不保存真实账户凭据；合规红线见 README「项目边界」
- 行情时效依赖 MEXC 可用性；`market.py` 有 30s 陈旧判定
- macOS 用 launchd 常驻，Linux 用 systemd + nginx。单进程内的 `paper_auth.py` 管理会话及登录限速，重启清空两者。
- 单进程内并发；Bench 与 AutoTick 共用进程（各自独立线程）

**已规划的演进方向**
- 阶段 5：学习模块（信号讲解、复盘报告、知识库）
- 共振阈值自适应（行情波动大时要求 3 因子确认）
- 策略参数自适应 / 因子权重
- 真实资金接入（需先确认合规，另设计 API Key 管理与更严风控）

---

*本文档与 `docs/DATA_MODEL.md`、`docs/API.md`、`docs/DEPLOYMENT.md`、`docs/CHANGELOG.md` 配套阅读。*
