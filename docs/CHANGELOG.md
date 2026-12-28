# 变更记录（CHANGELOG）

> 面向接手的开发者。本文档沉淀本项目从诞生到当前的全部架构演进与功能修改，按日期分组，与 git 提交一一对应。格式遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 精神。

---

## [Unreleased] — 2026-12-28

- 会话过期后登出返回 JSON 401 并触发登录跳转。
- 兼容 Python 3.8 的静态文件与 API 路径处理。
- 仅允许在回环地址启动控制台。

### Added — GitHub Actions CI

- 每次 push 和 pull request 自动检查全仓空白字符、Python / JavaScript / Bash 语法并运行全量 unittest。清理 3 处 Markdown 行尾空格。

## [Unreleased] — 2026-12-27

- 增加腾讯云 nginx HTTPS 站点、systemd 低权限服务和部署验证步骤。
- 控制台新增中文登录页、退出登录入口和会话失效跳转。
- 服务端新增单用户 PBKDF2 登录、会话过期与注销、IP 限速和 SSE 会话检查。所有 POST 需要 `X-Paper-CSRF: 1`。

## [Unreleased] — 2026-08-07

### Fixed — 导师每轮注入实时实操数据（模拟跑盘结果即时可见）

- **根因**：实操数据只在苏格拉底开课瞬间注入一次，chat 模式完全不注入，且内容缺少实时行情/持仓细节/策略实验室战绩
- **重构 `build_context_payload`**：每轮对话动态拼装完整实操上下文——
  实时行情（MEXC ticker：价格/24h/资金费率，失败降级）、账户权益与回撤、风控状态、
  持仓明细（含未实现盈亏）、挂单/草案、最近 5 笔交易（策略/形态/原因/价格/盈亏）、
  策略归因 Top3（按净盈亏）、**策略实验室战绩**（data/bench 各策略权益/交易/盈亏）、回测 Top3
- **注入机制**：`tutor_chat` 每轮把「【当前实操数据】」拼进 Responses API 的 `instructions`（动态刷新），
  教学引导 system 只保留指令不再内嵌数据；知识库 prompt 强化"必须引用真实数字教学"
- **测试**：106 全过（新增实操上下文丰富性用例；tutor 相关测试 patch fetch_mexc 避免真实网络）

### Changed — 导师切换 DeepSeek 原生 Responses API + 模型自由填写

- **调用升级为 DeepSeek 官方原生 Responses API**（`POST {base_url}/responses`，OpenAI Responses 格式，官方文档 api-docs.deepseek.com/guides/responses_api）
  - 请求：`model` + `instructions`（系统提示）+ `input`（对话消息数组，Responses API 无状态需自带历史）+ `temperature` + `max_output_tokens`
  - 响应解析：`output[]` → `message` item → `content[]` 的 `output_text` 拼接（`_extract_output_text`）
  - 会话拆分：知识库 prompt 作为 `instructions`，引导 system + user/assistant 历史作为 `input`（切片传递）
- **模型名自由填写**（cc-switch 风格）：配置校验从白名单改为任意非空字符串；默认模型 `deepseek-v4-flash`（Responses API 当前唯一官方支持，v4-pro 8 月初加入）
- 前端：模型下拉改为自由文本输入框（默认 `deepseek-v4-flash`，placeholder 提示可填自定义网关模型名）
- **测试**：105 全过（新增 Responses 请求格式/端点断言、output 解析、API 错误转译、自由模型名；下划线函数 `_call_deepseek` 需经 `paper.tutor` 模块引用——`import *` 不导出）

### Added — AI 学习导师（苏格拉底式教学，参考 DeepTutor）

- 新增 `scripts/paper/tutor.py`：DeepSeek 驱动的交易教学引擎
  - **零依赖**：Responses API 用 urllib 直调；模型自由填写（默认 `deepseek-v4-flash`）
  - **本地化与安全**：API Key 存 `data/tutor_config.json`、会话存 `data/tutor_sessions.json`（均 gitignore）；任何响应只返回掩码 Key（`sk-****abcd`）
  - **苏格拉底教学法**（参考 HKUDS/DeepTutor）：system prompt 内嵌知识库（Paul Wei 哲学/10 策略/风控/复盘）+ 反问引导规则——先提问→评估→追问/纠正→总结，一次一个知识点
  - **个性化**：每条对话注入当前实操数据（行情/权益/持仓/最近交易/回测 Top3）；socratic 开课自动注入「只问一个引导性问题」指令
  - 会话持久化（保留最近 40 条）、`reset` 开新课、`clear` 清空
- API：`GET/POST /api/tutor/config`、`POST /api/tutor/chat`（mode: chat/socratic）、`POST /api/tutor/clear`
- 前端「AI 学习导师」面板（复盘之后）：消息气泡聊天 UI（bot 左/user 右）、自由问答/反问教学模式切换、API Key 配置区（password 输入 + 掩码状态）、清空会话、Enter 发送、发送 loading
- **测试**：新增 6 用例（配置掩码不泄露、未配置拒绝、会话持久化、socratic 开课注入、非法 mode、知识库 prompt）；**101 全过**（patch 模块本体隔离真实 data/，`import *` 只拷贝值的坑已记）
- 文档：README 特性、API.md §1.13、ARCHITECTURE 模块、CHANGELOG

### Added — 回测生态完善（CLI / 曲线对比 / 逐笔展开 / 实验室联动）

- **CLI `backtest` 子命令**：`paper_bot.py backtest --interval Min60 --days 30 --modes combo,meanrev`，不依赖账本，输出 JSON 统计（裁剪曲线）
- **回测 API 增强**：`GET /api/backtest` 每个结果新增 `equity_curve`（抽样 120 点）与 `trades_detail`（逐笔回测交易，自带复盘字段：形态/理由/入场出场/盈亏/原因/计划止损止盈）
- **回测面板升级**：
  - 顶部**多策略权益曲线对比图**（canvas，前 5 名，500U 基准虚线 + 图例 + 网格）
  - **点击策略行展开逐笔回测交易**（事件委托，复用复盘字段渲染）
  - 窗口缩放自动重绘曲线
- **策略实验室联动**：bench 表格为每个策略标注**回测排名徽章**（#1-#3 金色高亮），直接指导勾选哪个策略跑实验室
- **测试**：新增 2 用例（include_trades 明细字段、CLI backtest fixture 隔离）；95 全过
- 文档：README CLI 表、API.md §1.11/§1.12、ARCHITECTURE 测试数、CHANGELOG

### Added — 策略回测（历史检验）

- 新增 `scripts/paper/backtest.py`：历史回测引擎
  - `fetch_history_klines`：MEXC startTime 分页拉取历史 K 线（上限 180 天），10 分钟 TTL 缓存，fixture 隔离
  - `analysis_from_klines`：从 K 线窗口轻量构造兼容 analysis（MA/ATR14/30日区间/支撑压力/4h 结构/量能；资金费率用当前 ticker 近似、周线用日线聚合近似，结果标注）
  - `run_backtest` / `backtest_all`：**完全复用生产逻辑**（choose_short_setup → build_short_plan → execution 撮合/止盈止损），保证回测与实盘行为一致；回测交易自带复盘字段
  - 输出：信号/挂单/成交/胜率/盈亏比/净盈亏/最大回撤/权益曲线，按净盈亏降序
- API：`GET /api/backtest?interval=&days=&modes=`（非法 interval 返回 400）
- 前端：「策略回测」面板（策略对比与复盘之间）——周期（1时/4时/日）× 天数（7/30/90）+ 排名徽章 + 净盈亏条形 + 近似性/全自动假设提示；页面加载静默跑一次（缓存秒回）
- **测试**：新增 7 用例（analysis 字段/fixture 拉取/非法周期/统计结构/未知模式拒绝/排序容错/模式标签）；93 全过
- 文档：README 特性与 API、docs/API.md §1.11、ARCHITECTURE 模块与职责表、CHANGELOG

### Added — 技术选型与运行逻辑文档

- 新增 `docs/TECH_DECISIONS.md`：完整技术栈选择论证——http.server vs FastAPI、**SSE vs WebSocket**（为什么单向推送选 SSE、何时该切 WS）、REST 轮询 vs WebSocket 行情流、前端原生 vs 框架、单 JSON vs SQLite；每项给出迁移触发条件与迁移路径
- 新增 `docs/RUNTIME.md`：后台运行逻辑全解——出单判断链路（暂停→日损锁定→单方向→冷却→分析→策略 7 道关卡）、自动循环生命周期、熔断、机器人模式、**是否需要 Agent** 专章（结论：当前纯规则引擎不需要也不建议引入；Agent 只适合未来做解释层，且须与交易执行路径隔离）
- README 文档索引补充两份新文档；ARCHITECTURE §6 ADR 链接到 TECH_DECISIONS

### Added — 阶段 3：实时推送 + 多策略并行

- **SSE 实时状态推送**（`/api/events`）
  - 后端：`_state_dirty` 事件 + `notify_state_changed()`（所有写操作、自动循环每轮、启停/熔断后触发）；SSE 流 2 秒心跳兜底；断连静默
  - 前端：`EventSource` 订阅，收到 status 立即渲染；SSE 断线自动降级 15s 轮询，EventSource 自动重连
  - 零依赖：SSE 是 HTTP 标准，无需 WebSocket 库
- **策略实验室（多策略对比）**：`BenchController`
  - 每策略独立模拟账本 `data/bench/{mode}.json`（已 gitignore），自动 init 500U + scan + 自动挂单
  - 单策略失败不影响其他；API：`/api/bench/status|start|stop`
  - 前端「策略对比」面板：勾选策略 → 启动 → 表格对比权益/交易/胜率/净盈亏/上次信号
- **测试**：`test_paper_server.py` 补齐（AutoTick/Bench 相关），测试总数 **86**

### Added — 阶段 4：数据沉淀与交易复盘

- **复盘数据自包含链路**：plan → order → position → trade 全程携带 `strategy_mode` / `setup_type` / `plan_reason` / `setup_checklist`（快照复制，非引用；计划被清理也可回溯）
- `reporting.trade_reviews`（逐笔复盘，含持仓时长）+ `strategy_breakdown`（策略归因）
- API：`GET /api/reviews`；前端「交易复盘」面板（归因表 + 逐笔卡片，checklist 可展开）
- **测试**：新增复盘上下文/归因/close_position 快照用例

### Changed

- README：特性与 API 表同步 SSE/策略实验室/复盘

---

## [2026-08-07] — 交互体验与文档体系

### Added — K 线悬停交互（提交 `2f992f7`）

- 双层 canvas：底层静态图（蜡烛/均线/成交量/标记线）+ 光标层（十字线/OHLC 面板）
- 悬停交互：垂直十字线吸附蜡烛、水平线跟随鼠标、右侧价格轴与底部时间轴标签、右上角 OHLC 面板（时间/开/高/低/收/量 + 涨跌色条）
- 支持触屏（touchstart/touchmove）；数据更新自动清除过期光标；移动端断点适配双层结构

### Added — 提交规范固化（提交 `3cdfbe0`）

- 新增 `CONTRIBUTING.md`：Conventional Commits 规范（type/scope 表、subject/body 规则）、分支推送约定、分层依赖与新增策略步骤、测试要求、本地开发部署
- README 测试章节链接 CONTRIBUTING

### Added — 交易终端布局与 K 线响应优化（提交 `1ce4746`）

- 页面顶部左右分栏交易终端：左 K 线（~80%）、右价格信息栏（~20%，BTC 实时价/24h 涨跌/权益/今日盈亏/回撤/风控状态）；原指标卡并入右栏；渲染逻辑零改动
- K 线后端 15s TTL 缓存（线程安全、fixture 隔离）：重复请求 0.83s → 0.002s
- 周期切换即时反馈：按钮高亮 + 旧数据重绘 + 加载态；请求序号防竞态；启动预热常用周期
- 测试增至 78（新增 fixture 缓存隔离验证）

### Changed

- 前端布局：K 线前移至页面首位，移除原独立 K 线面板（并入终端）
- 响应式：≤900px 上下堆叠 + 信息栏 4 列横排；≤560px 2 列、canvas 320px

---

## [2026-08-07] — 架构重构里程碑（提交 `10b0dd8`）

### Refactored — 单体脚本拆分为分层包

- 3023 行单体 `paper_bot.py` → `scripts/paper/` 分层包（18 模块，~3200 行）
  - 基础层：`constants` / `utils` / `state`（含 fcntl 文件锁、备份、迁移）
  - 数据层：`market`（MEXC ticker/K 线 + TTL 缓存 + analyze 调用）
  - 风控层：`control`；策略层：`checklist` + `strategies/` 子包（base/classic/price/factors/combo）
  - 计划层：`plan`；执行层：`execution`；报表层：`reporting`；接口层：`commands` / `cli`
- 依赖严格自上而下无循环；`paper_bot.py` 改为兼容门面（`from paper import *`），tests/server/CLI **零改动**
- 拆分方法：AST 驱动脚本按函数精确切分 + 自动分析依赖生成 import（函数体零改动）

### Fixed — 拆分暴露的历史隐患

- AST `node.lineno` 不含装饰器行 → `@contextmanager` 丢失（文件锁失效），修复为取 `decorator_list` 最早行
- 模块下沉一级后 `Path(__file__).parents` 解析错位 → `DEFAULT_STATE_PATH` 指向不存在的 `scripts/data/`，修为 `parents[2]`
- 补齐遗漏的 stdlib import（`fcntl` / `SimpleNamespace` / `urllib.request`）
- 清理误生成的 `scripts/data/`，`.gitignore` 增补

### Added

- `scripts/install_launch_agent.sh`：macOS launchd 常驻一键脚本
- README 完整重写：架构目录树、模块职责表、10 策略详解、CLI/API 参考、风控、数据来源、边界
- 测试总数 **77**（重构前后一致，零回归）

---

## [2026-08-05] — 前端深度优化 + 策略模式标定（提交 `7b9c1d7`）

### Added — 前端交互与展示深度优化（web/）

- Sticky 毛玻璃顶栏：实时价 + 24h 涨跌 + 连接状态倒计时常驻
- 指标卡置顶；计划/持仓双栏并列；使用说明移至底部
- 统一设计 token；数字 `tabular-nums`；键盘 focus-visible；`prefers-reduced-motion` 降级
- 价格变动闪烁（涨绿跌红）、按钮级 loading spinner、toast 可关闭 + 堆叠上限、空态统一
- 权益曲线新增起始权益基准虚线

### Added — 策略模式与标定（后端配套）

- 策略模式 `strict`/`practice`、冷却分级（出单 3min / 观望 10s / 练习不冷却）
- 做空条件检查 + 近高点/压力区标定（`calibrate_short_setup.py`）
- 测试总数 **47**；`.gitignore` 增补本地账本与 `.workbuddy/`

---

## [2026-06-01] — 恢复控制与自动化安全（提交 `ff62766`、`5db68e7`）

- **恢复控制**（`ff62766`）：熔断后一键恢复、错误计数可视化、状态快照完整性
- **自动化安全**（`5db68e7`）：自动运行自检前置、连续错误自动停机（熔断）、运行参数校验（间隔/错误上限钳制）
- **控制改进**（`360387a`）：暂停/恢复新草案、取消草案/挂单、冷却配置化
- **机器人基础**（`153f412`、`b9babc0`）：
  - `b9babc0`：BTC paper 交易机器人初版——限价做空撮合、计划/挂单/持仓/交易账本、权益快照
  - `153f412`：自动化改进——Tick/Scan 自动循环、preflight 自检、状态报表

---

## [2026-05-03] — 技能初建与安全强化（提交 `b583d0c`、`5c6bd7b`、`bd149cc`）

- `bd149cc`：Skill 安全性扫描，添加安全审查报告与操作日志
- `5c6bd7b`：强化安全性与合规性，优化 paulwei-crypto 技能
- `b583d0c`：添加 Paul Wei 加密交易技能及评估框架（`references/framework.md`）与市场分析脚本（`scripts/analyze.py`：多交易所行情竞速、MA/支撑压力/结构/费率分析）

---

## [2026-04-23] — 项目诞生（提交 `18c69ee`、`0315b84`）

- 首个版本与 260423 更新：Paul Wei 交易框架文档与技能骨架

---

## 附录：演化时间线（速览）

| 时间 | 里程碑 |
|---|---|
| 2026-04-23 | 项目诞生：框架文档 + 技能骨架 |
| 2026-05-03 | 安全强化 + 市场分析脚本（analyze.py） |
| 2026-05-27 ~ 06-01 | paper 交易机器人：撮合/风控/自动循环/熔断 |
| 2026-08-05 | 前端深度优化 + 策略模式标定（47 测试） |
| 2026-08-07 | 分层重构（77 测试）→ 终端布局 + K 线优化（78）→ K 线交互（86 覆盖后续）→ **SSE + 策略实验室 + 交易复盘（86）** |

> 提交规范见 [CONTRIBUTING.md](../CONTRIBUTING.md)。新功能/修复必须在本文件追加一条（按日期分组）。
