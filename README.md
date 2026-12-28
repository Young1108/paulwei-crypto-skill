# paulwei-crypto

基于 Paul Wei（[@coolish](https://x.com/coolish)）公开实盘数据逆向工程的加密货币交易辅助 skill。

Paul Wei 是 BitMEX 官方 Hall of Legends 认证交易员，6 年公开实盘：173,058 笔成交，最新调整后财富 52x（相对 2020 年初始基准）。

本仓库提供一个**纯本地、零真实资金**的 BTC 永续合约**模拟交易练习器**：用真实公开行情驱动，在本地账本上练「出计划 → 挂限价单 → 等成交 → 看盈亏」的完整流程，内置 10 种可切换的做空策略与多因子共振仓位管理。

---

## 目录

- [核心特性](#核心特性)
- [架构与模块](#架构与模块)
- [策略体系](#策略体系)
- [快速开始](#快速开始)
- [CLI 命令参考](#cli-命令参考)
- [Web API 参考](#web-api-参考)
- [前端控制台](#前端控制台)
- [风控规则](#风控规则)
- [数据来源与代理](#数据来源与代理)
- [测试](#测试)
- [开发者文档](#开发者文档)
- [Paul Wei 的交易风格](#paul-wei-的交易风格)
- [项目边界](#项目边界)

---

## 核心特性

- **纯 Paper 模拟**：账本只写本地 `data/paper_state.json`，不连接真实账户、不需要 API Key、不下真实订单
- **10 种做空策略**：从价格结构到资金费率/量能/周线多因子，再到多因子共振组合
- **三维共振仓位**：共振因子越多，仓位越大（0.5% → 1.0% 硬上限内），对应魏神「三维共振入场」理念
- **实时 K 线可视化**：手绘 canvas 蜡烛图（零第三方依赖），叠加均线、成交量、挂单/止损/止盈标记线，悬停十字光标 + OHLC 面板
- **SSE 实时推送**：状态变更秒级到达前端，断线自动降级轮询
- **策略实验室（多策略对比）**：每个策略独立模拟账户并行自动运行，跑出各策略真实战绩
- **策略回测（历史检验）**：用 MEXC 历史 K 线（1时/4时/日 × 7/30/90 天）回放全部策略，立即看出哪个策略适合当前行情（胜率/盈亏比/回撤排行）
- **交易复盘**：逐笔交易回溯（策略/形态/入场理由/条件明细/持仓时长）+ 策略归因（哪个策略在赚钱）
- **AI 学习导师**：内置苏格拉底式教学（参考 DeepTutor）——DeepSeek 驱动（自配 API Key，仅存本机不入库），结合你的真实实操数据（行情/持仓/复盘/回测）反问引导式教学，自由问答 / 反问教学双模式
- **完整风控**：单笔标准风险 0.5%、最大 1%、杠杆上限 3x、日内亏损 2% 锁定
- **机器人模式（全自动闭环）**：勾选后 Scan 出单自动确认挂单，自动止盈止损，一键紧急停止；不勾选则仍只生成待确认草案
- **自动运行**：支持 Tick/Scan 自动循环，运行前自检 + 连续错误熔断
- **CLI + Web 双入口**：命令行批处理 + 本地 Web 控制台

---

## 架构与模块

按软件工程脚手架拆分，交易引擎是一个分层的 Python 包 `scripts/paper/`，替代早期的单体脚本。

### 目录结构

```
paulwei-crypto-skill/
├── README.md
├── SKILL.md                      # skill 定义
├── scripts/
│   ├── paper/                    # ★ 交易引擎包（核心）
│   │   ├── __init__.py           # 聚合导出公共 API（兼容门面）
│   │   ├── constants.py          # 常量配置 + PaperBotError
│   │   ├── utils.py              # 时间/格式化/校验/数学 helper
│   │   ├── state.py              # 账本状态：加载/保存/迁移/初始化 + 备份
│   │   ├── control.py            # 风控与交易控制：冷却/暂停/取消/日损锁定
│   │   ├── market.py             # 行情获取：MEXC 行情、多周期 K 线、analyze 调用
│   │   ├── checklist.py          # 做空条件结构化评估（UI 展示差哪条）
│   │   ├── strategies/           # 策略子包
│   │   │   ├── __init__.py       # 策略注册与分发（choose_short_setup）
│   │   │   ├── base.py           # 公共构件：checklist 组装、placeable/wait payload
│   │   │   ├── classic.py        # strict / practice（价格结构综合判断）
│   │   │   ├── price.py          # meanrev / trend / breakout / grid
│   │   │   ├── factors.py        # funding / volume / weekly
│   │   │   └── combo.py          # 多因子共振 + 共振强度联动仓位
│   │   ├── plan.py               # 交易计划构建：分档、止损止盈、仓位计算
│   │   ├── execution.py          # 撮合与持仓执行：成交、止盈止损、权益快照
│   │   ├── reporting.py          # 绩效与状态报表
│   │   ├── preflight.py          # 运行前自检
│   │   ├── commands.py           # CLI 子命令实现
│   │   └── cli.py                # 命令行入口（argparse）
│   ├── paper_bot.py              # 兼容门面：re-export paper 包 + CLI 入口
│   ├── paper_server.py           # 本地 Web 服务（HTTP API + 静态前端）
│   ├── analyze.py                # 市场结构分析（独立脚本）
│   └── calibrate_short_setup.py  # 策略标定脚本
├── web/                          # 前端控制台（原生 HTML/CSS/JS，零依赖）
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── tests/                        # 测试套件（unittest，112 用例）
│   ├── test_paper_auth.py
│   ├── test_paper_bot.py
│   └── test_paper_server.py
├── data/                         # 本地账本（gitignore，不入库）
├── references/                   # 标定数据
└── docs/                         # 策略文档
```

### 分层职责

| 层 | 模块 | 职责 |
|---|---|---|
| **基础层** | `constants` / `utils` / `state` | 常量、工具函数、账本读写与备份，无业务逻辑 |
| **数据层** | `market` | MEXC 公共行情、K 线、analyze 调用，唯一的外部数据源入口 |
| **风控层** | `control` | 冷却、暂停/恢复、取消、日损锁定、订单查询 |
| **策略层** | `checklist` + `strategies/` | 条件评估与 10 种策略的入场判断 |
| **计划层** | `plan` | 把策略信号转成可执行的分档限价计划 |
| **执行层** | `execution` | K 线撮合、止盈止损、权益快照 |
| **报表层** | `reporting` | 绩效统计、风控摘要、状态载荷 |
| **接口层** | `commands` / `cli` / `paper_server` | CLI 子命令与 Web API |

**依赖方向严格自上而下**（接口层 → 报表/执行 → 计划 → 策略 → 风控 → 数据 → 基础），无循环依赖。

### 兼容性说明

`scripts/paper_bot.py` 现在是**兼容门面**：内部 `from paper import *`，对外保持原有的 `import paper_bot` 与 CLI 用法不变。所有历史调用方（测试、Web 服务、文档命令）零改动。

---

## 策略体系

所有策略**只做 BTC 做空**、**只用限价挂单**（不追价）、**共享同一套风控**（0.5% 风险 / 3x 杠杆上限 / 日损 2% 锁定），区别仅在入场条件。通过前端「策略模式」卡片或 CLI `--strategy-mode` 切换。

### 价格结构驱动（classic / price）

| 模式 | 名称 | 入场逻辑 |
|---|---|---|
| `strict` | 严格模式 | 魏神风格：破位/双均线弱势/4h 下降/靠近压力区综合确认，不够就观望 |
| `practice` | 练习模式 | 放宽确认，用于熟悉挂单流程，计划标注 practice |
| `meanrev` | 均值回归 | 短线超买（偏离 MA7 ≥ +2%）且 4h 非上升 → 上方挂空等回落 |
| `trend` | 趋势跟随 | 双均线下方 + 4h 下降 + 回抽空间 ≤1.5% → 回抽 MA7 挂空 |
| `breakout` | 突破做空 | 海龟式：临近或跌破 30 日低点 → 破位反抽区挂空 |
| `grid` | 做空网格 | 4h 震荡 + 30 日区间 ≥4% → 区间上半部分批挂空（高风险练习型） |

### 独立因子驱动（factors）

| 模式 | 名称 | 入场逻辑 | 独立因子 |
|---|---|---|---|
| `funding` | 资金费率偏向 | 多头持续付费过热（8期均值 ≥+0.05%）+ 价格承压 → 挂空 | 资金费率 |
| `volume` | 缩量反弹空 | 量比 <0.7（缩量）+ 反弹至均线压力 → 动能衰竭挂空 | 量能 |
| `weekly` | 周线共振空 | 周线下降 + 日线弱势（MA14 下方偏离 ≤1%）→ 反抽挂空 | 周线 |

### 多因子组合（combo）

| 模式 | 名称 | 入场逻辑 |
|---|---|---|
| `combo` | 多因子共振 | 价格结构/资金费率/量能/周线 4 维至少 2 个同时确认 → 挂空 |

**共振强度联动仓位**（对应「三维共振才加大仓位」）：

| 共振因子数 | 风险比例 | 说明 |
|---|---|---|
| 2 个 | 0.5%（标准） | 基础仓位 |
| 3 个 | 0.75% | 共振增强 |
| 4 个 | 1.0%（硬上限） | 满共振，顶到单笔上限 |

> 即便满共振也**绝不突破 1% 单笔风险硬上限**——加仓是在风控框架内用满额度，不是突破风控。4h 强上升趋势为硬过滤，任何共振都不逆势做空。

---

## 快速开始

### 环境要求

- Python 3.6+（系统通常已有）
- **无需安装任何 Python 第三方库**，无需 Binance API Key

### 命令行（CLI）

```bash
# 初始化 500U 模拟账户
python3 scripts/paper_bot.py init --balance 500

# 扫描一次：刷新行情 + 尝试生成做空计划（新手首选）
python3 scripts/paper_bot.py scan --symbol BTCUSDT --side short

# 查看状态
python3 scripts/paper_bot.py status
```

### 本地 Web 控制台（推荐）

```bash
python3 scripts/paper_server.py --host 127.0.0.1 --port 8787
```

然后打开 [http://127.0.0.1:8787](http://127.0.0.1:8787)。

未设置认证变量时仅限 `127.0.0.1` 本地开发免登录。公网部署请按[腾讯云 HTTPS 部署指南](deploy/README.md)配置登录、systemd 和 nginx。脚本调用所有 POST 接口时需带 `X-Paper-CSRF: 1`。

隔离演练账本可指定独立路径：

```bash
python3 scripts/paper_server.py --host 127.0.0.1 --port 8787 --state-path /tmp/btc-paper-demo.json
```

### 常驻部署（开机自启，macOS）

把 Web 服务注册为 launchd 用户级服务，开机自启 + 崩溃自动拉起：

```bash
bash scripts/install_launch_agent.sh
```

停止常驻服务：

```bash
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.paulwei.paper-server.plist
```

### 最小使用流程

1. 需要重开时点「重置 500U 账户」（旧账本自动备份到 `data/backups/`）
2. 点「扫描一次」，系统判断行情并给出入场/止损/止盈计划
3. 有草案且认可风险时，点「确认为模拟挂单」
4. 反复点「刷新并模拟成交」等价格触发，或开「自动运行」
5. 不想做了点「取消草案/挂单」

---

## CLI 命令参考

| 命令 | 作用 | 常用参数 |
|---|---|---|
| `init` | 初始化/重置模拟账户 | `--balance 500` `--state-path` |
| `scan` | 刷新行情 + 尝试出计划 | `--symbol BTCUSDT --side short` |
| `propose` | 只生成做空草案，不推进成交 | `--strategy-mode combo` `--force` |
| `place` | 把待确认草案变成模拟挂单 | `--plan-id <PLAN_ID>` |
| `tick` | 拉最新行情，检查成交/止盈止损 | — |
| `cancel` | 取消草案/挂单 | `--all` |
| `pause` / `resume` | 暂停/恢复新草案生成 | `--reason` |
| `status` | 查看账户/持仓/风控状态 | — |
| `settings` | 更新设置（冷却、策略模式） | `--strategy-mode` `--proposal-cooldown-seconds` |
| `preflight` | 运行前自检 | `--mode scan` |
| `backups` | 列出账本备份 | — |
| `backtest` | 历史回测全部策略 | `--interval Min60 --days 30 --modes combo,meanrev` |

所有命令支持 `--state-path <路径>` 指定独立账本（`backtest` 不依赖账本文件）。

### 策略模式切换

```bash
python3 scripts/paper_bot.py settings --strategy-mode combo
python3 scripts/paper_bot.py settings --strategy-mode funding
```

可选值：`strict` / `practice` / `meanrev` / `trend` / `breakout` / `grid` / `funding` / `volume` / `weekly` / `combo`

---

## Web API 参考

`paper_server.py` 暴露的本地 HTTP API（默认 `http://127.0.0.1:8787`）：

### GET

| 路径 | 说明 |
|---|---|
| `/api/status` | 完整状态：行情、权益、持仓、挂单、风控、绩效、策略模式 |
| `/api/health` | 健康检查 + 自动运行快照 |
| `/api/klines?interval=&limit=` | 多周期 K 线（`Min1/5/15/30/60`、`Hour4`、`Day1`、`Week1`） |
| `/api/backtest?interval=&days=` | 历史回测：全部策略在指定周期/天数的胜率/盈亏比/回撤排行 |
| `/api/backups` | 账本备份列表 |
| `/api/settings` | 当前设置 |
| `/api/preflight` | 运行前自检 |
| `/api/export/state` | 导出完整账本 JSON（下载） |

### POST（统一 `{"ok": bool, ...}`）

| 路径 | 说明 |
|---|---|
| `/api/init` | 初始化账户 `{balance}` |
| `/api/scan` | 扫描出计划 `{symbol, side, risk_pct, leverage}` |
| `/api/propose` | 生成草案 |
| `/api/place` | 确认挂单 `{plan_id}` |
| `/api/tick` | 推进成交 |
| `/api/cancel` | 取消 `{all}` |
| `/api/pause` / `/api/resume` | 暂停/恢复 `{reason}` |
| `/api/settings` | 更新设置 `{strategy_mode, proposal_cooldown_seconds}` |
| `/api/preflight` | 自检 `{mode}` |
| `/api/auto/start` | 启动自动运行 `{mode, interval_seconds, max_consecutive_errors, auto_confirm, ...}` |
| `/api/auto/stop` | 停止自动运行 |
| `/api/auto/reset` | 重置熔断 |
| `/api/bench/status` | 策略对比状态（各策略独立账本战绩） |
| `/api/bench/start` | 启动策略对比 `{strategies, interval_seconds}` |
| `/api/bench/stop` | 停止策略对比 |
| `/api/reviews` | 交易复盘（逐笔回溯 + 策略归因） |
| `/api/events` | SSE 实时事件流（状态变更秒级推送） |

---

## 前端控制台

原生 HTML/CSS/JS，**零第三方依赖**，手绘 canvas 图表。

- **Sticky 顶栏**：实时价 + 24h 涨跌 + 连接状态倒计时（每 15s 自动刷新）
- **交易终端布局**：页面顶部左右分栏——左侧大 K 线图（约 80%），右侧价格信息栏（约 20%，BTC 实时价/24h 涨跌/账户权益/今日盈亏/最大回撤/风控状态）；窄屏自动转上下堆叠
- **实时 K 线**：蜡烛图 + MA7/MA14 + 成交量 + 挂单/止损/止盈标记线，周期可切（1分/5分/1时/4时/日）
- **操作引导**：「现在该做什么」+ 绿色主按钮，按账户状态自动推荐下一步
- **策略模式**：10 张卡片即时切换，附条件 checklist 直观显示差哪条
- **绩效看板**：权益曲线（含起始基准线）、最近交易、风控事件

---

## 风控规则

| 规则 | 数值 |
|---|---|
| 单笔标准风险 | 0.5% 账户净值 |
| 单笔最大风险 | 1.0%（硬上限，combo 满共振顶到此） |
| 最大杠杆 | 3x |
| 日内亏损锁定 | 累计亏损达 2% 后停止生成新计划 |
| 挂单过期 | 草案 4 小时未确认自动失效 |
| K 线幂等 | 同一根 1 分钟 K 线不重复成交/止盈止损 |

---

## 数据来源与代理

- 实盘档案：[BTC-Trading-Since-2020](https://github.com/paulwei-coolish/BTC-Trading-Since-2020)（173,058 笔成交，2020–2026）
- 实时行情：MEXC 合约公共 API（`contract.mexc.com`），无需 API Key；`analyze.py` 支持并发竞速 MEXC/Bitget/Binance/OKX/Bybit
- 实时账户看板：[wsnb.online](https://wsnb.online)

### 代理说明

命令行 Python 进程只可靠读取 `HTTPS_PROXY` / `HTTP_PROXY` / `ALL_PROXY` 等标准环境变量。仅在合规网络与合规市场数据访问条件下配置代理；不要用代理绕过交易所、地区、KYC 或服务条款限制。

可用环境变量调整行情路由：

```bash
# 请求级超时 / 整体路由窗口
PAULWEI_MARKET_REQUEST_TIMEOUT=2.0 PAULWEI_MARKET_ROUTE_TIMEOUT=4.0 python3 scripts/analyze.py BTCUSDT

# 限制数据源
PAULWEI_MARKET_PROVIDERS=okx,bybit python3 scripts/analyze.py BTCUSDT

# 强制走系统代理 / 强制 urllib
PAULWEI_MARKET_PROXY_MODE=system PAULWEI_MARKET_HTTP_CLIENT=urllib python3 scripts/analyze.py BTCUSDT
```

---

## 测试

```bash
python3 -m unittest discover -s tests -q
```

112 个用例覆盖：登录与会话、CSRF、限速、策略各模式 placeable/wait 路径、共振仓位、风控锁定、撮合幂等、备份、K 线解析（含缓存隔离）、自动确认挂单、复盘沉淀、回测引擎、CLI 全链路等。

> 提交与开发约定（commit 规范、模块边界、新增策略步骤）见 [CONTRIBUTING.md](CONTRIBUTING.md)。

---

## 开发者文档

面向接手的开发者（可交付给任意开发者独立上手），`docs/` 目录：

| 文档 | 内容 |
|---|---|
| [ARCHITECTURE.md](docs/ARCHITECTURE.md) | 架构设计：分层与模块职责、策略体系、运行时架构（自动循环/SSE/Bench）、数据流、关键设计决策（ADR）、扩展指南 |
| [RUNTIME.md](docs/RUNTIME.md) | 后台运行逻辑：出单判断链路（7 道关卡）、自动循环/熔断/机器人模式、**是否需要 Agent**（当前纯规则引擎，Agent 只适合未来解释层） |
| [TECH_DECISIONS.md](docs/TECH_DECISIONS.md) | 技术选型：http.server vs FastAPI、**SSE vs WebSocket**、REST vs 行情流、前端框架、存储；各决策的迁移触发条件与路径 |
| [DATA_MODEL.md](docs/DATA_MODEL.md) | 数据模型：账本结构、设置、Plan/Order/Position/Trade 对象、复盘自包含链路、迁移策略 |
| [API.md](docs/API.md) | API 契约：全部 GET/POST 端点、请求/响应示例、SSE 事件格式、错误约定 |
| [DEPLOYMENT.md](docs/DEPLOYMENT.md) | 部署运维：快速启动、launchd 常驻、升级流程、故障排查手册、备份恢复 |
| [CHANGELOG.md](docs/CHANGELOG.md) | 变更记录：全部提交与架构演进的逐条沉淀 |

**约定**：修改架构/数据/API/部署行为时，必须同步上述文档并在 CHANGELOG 追加一条（见 CONTRIBUTING）。

---

## Paul Wei 的交易风格

他的方法与大多数散户直觉相反：

- **不追价**：所有建仓通过限价挂单完成，等价格来。建仓中位耗时 3.5 小时
- **小仓位 + 明确失效条件**：单笔标准风险仅 0.5%，止损单使用率 <1%，但前提是小仓位与退出计划
- **逆势思维**：MA30 偏低 >10% 倾向建多抄底，偏高 >10% 倾向减仓或做空波段
- **接受低胜率**：方向段胜率仅 26.3%，但利润因子 6.87，靠高不对称性盈利
- **三维共振入场**：方向、结构、资金费率信号同时出现才加大仓位（本工具 `combo` 策略的落地）
- **分批出场**：动能减弱开始减仓，历史平均在最大有利偏移 84% 处退出

> 本工具生成的入场区和仓位计划，设计用于**限价挂单**，不是追价市价进场。

---

## 项目边界

- 本工具**不执行实际交易**，仅提供教育性模拟与风险校验
- Paper 账本只写本地 `data/paper_state.json`，不保存任何真实账户凭据
- 相对强弱（BTC/NASDAQ 比率）需在 TradingView 手动确认，本工具不获取 NASDAQ 数据
- MA30 ±10% 阈值基于 BTC 历史数据，用于其他币种为合理推断，非实证结论
- **方向判断由用户主导**，本工具提供结构信息和风险校验，不替代判断

---

*基于 Paul Wei (@coolish) 公开实盘档案逆向工程。不构成投资建议。*
