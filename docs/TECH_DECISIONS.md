# 技术选型文档（TECH DECISIONS）

> 面向接手的开发者与决策者。本文档完整记录本项目的技术栈选择、备选方案对比、**实时推送为什么用 SSE 而不是 WebSocket**，以及未来迁移的触发条件与路径。本文档回答"为什么是现在这套技术"以及"什么时候该换"。

---

## 1. 技术栈总览

| 层 | 选型 | 备选方案 | 关键理由 |
|---|---|---|---|
| 后端运行时 | Python 3.8+（标准库） | FastAPI / Flask / Node | 零依赖、引擎逻辑用 Python 与数据脚本同构 |
| HTTP 服务 | `http.server.ThreadingHTTPServer` | FastAPI + uvicorn | 单用户本地、无鉴权需求、端点有限 |
| 实时推送 | **SSE**（Server-Sent Events） | WebSocket | 单向推送够用、标准 HTTP、EventSource 自动重连、零依赖 |
| 行情源 | MEXC 公共 REST API | WebSocket 行情流 | 低频轮询场景 REST 足够；K 线 15s TTL 缓存 |
| 前端 | 原生 HTML/CSS/JS + 手绘 canvas | React / Vue / ECharts / TradingView | 零构建零依赖、图表完全可控 |
| 数据存储 | 单 JSON 文件 + fcntl 锁 | SQLite / 内存态 | 可读可审、跨进程锁、规模适配 |
| 并发模型 | 线程（HTTP 每请求一线程 + 2 个后台线程） | asyncio | 本地低并发，线程模型简单直接 |
| 任务调度 | 线程内循环 + `threading.Event.wait` | APScheduler / cron | 零依赖、可中断睡眠 |

**核心约束（一切选型的出发点）**：

1. **零第三方依赖**——`git clone` 后直接跑，无 pip install、无 npm install、无构建步骤
2. **纯本地、纯模拟**——只监听回环地址，不接真实交易，无鉴权需求
3. **单用户低频**——Web 前端 1 个用户，操作间隔秒级，非高并发场景

---

## 2. 后端框架：http.server vs FastAPI

### 2.1 现状评估

| 维度 | 现状（http.server） | FastAPI 的优势 | 当前是否用得上 |
|---|---|---|---|
| 路由 | 手写 `if path == ...` 分支（~25 端点） | 装饰器路由 + 自动 OpenAPI | ✗ 端点少，手写可维护 |
| 校验 | 手写 `validate_*` + try/except | Pydantic 模型校验 | ✗ 已有 utils 校验 |
| 并发 | 每请求一线程（ThreadingHTTPServer） | async/await 高并发 | ✗ 单用户无并发压力 |
| 文档 | 手写 docs/API.md | 自动 Swagger UI | ✗ 文档已手工沉淀 |
| 依赖 | 零 | +fastapi/uvicorn/pydantic（数十 MB） | ✗ 破坏核心卖点 |

### 2.2 结论与迁移触发条件

**结论：当前阶段不迁移。** 这不是保守，而是规模判断——分层重构（`scripts/paper/` 包）已经把业务层与 HTTP 层解耦，**迁移成本被压低到只重写 `paper_server.py` 的路由层**（业务逻辑零改动）。

出现以下任一情况再迁移 FastAPI：

| 触发条件 | 场景 |
|---|---|
| ① 公网部署 + 多用户 | 需要鉴权、限流、HTTPS、自动文档 |
| ② WebSocket/长连接需求落地 | FastAPI 的 WS 支持是刚需（见 §3） |
| ③ 外部消费者调 API | OpenAPI 规范价值凸显 |
| ④ 前端切到框架 + 需要 CORS | 跨域、OPTIONS 预检等由框架统一处理 |

**迁移路径**（预计 1 天工作量）：

```
paper_server.py 的路由/静态托管 → FastAPI app
  · 写操作保持 run_paper_command（PAPER_OPERATION_LOCK + 文件锁 + notify）不变
  · GET 端点改 @app.get；POST 改 @app.post；SSE 改 StreamingResponse
  · paper 包业务层零改动
```

---

## 3. 实时推送：SSE vs WebSocket（核心决策）

### 3.1 为什么最终选了 SSE

本项目实时推送的需求是**单向**的：后端 → 前端推送状态快照（写操作、自动循环每轮、熔断）。这个需求恰好命中 SSE 的最优区间：

| 维度 | SSE（已选） | WebSocket |
|---|---|---|
| 方向性 | **单向**（服务端→客户端），恰好够用 | 双向，本项目不需要客户端推 |
| 协议 | 标准 HTTP 长连接，走 80/443 | 独立协议（ws/wss），需专门握手升级 |
| 浏览器端 | `EventSource`，**自动重连 + 断线恢复** | 需自己实现重连/心跳/缓冲 |
| 服务端 | 普通 HTTP handler 里 `while True` 写流 | 需升级握手、帧解析、ping/pong |
| 依赖 | **零**（标准库即可） | Python 标准库无 WS 实现，**必须引第三方库**（打破零依赖红线） |
| 心跳 | 天然：2s 定时推一条即可 | 需应用层实现 ping/pong |
| 扩展性 | 单连接单推，连接数多时占用线程 | 更节省连接资源（本项目单用户用不上） |

**代价（SSE 的局限，本项目如何规避）**：

- 单向 → 前端需要数据时仍用普通 `fetch` 拉取（K 线就是独立静默 fetch）
- 断线 → 前端已做**降级策略**：EventSource 断开后自动切回 15s 轮询，EventSource 自动重连成功后恢复推送

### 3.2 什么情况下应该切 WebSocket

| 触发条件 | 说明 |
|---|---|
| 需要客户端→服务端推送 | 如前端要发行情订阅请求、交易指令流 |
| 多用户高并发长连接 | 线程模型扛不住大量 SSE 连接时 |
| 高频行情流（毫秒级） | SSE 每连接一推送线程，高频下开销大 |

> 若未来接**真实交易所 WebSocket 行情**（那是外部连接，与前端推送无关），后端会多一个行情消费线程，前端推送仍可保持 SSE。

---

## 4. 行情获取：REST 轮询 vs WebSocket 行情流

| 维度 | REST 轮询（已选） | MEXC WebSocket 行情流 |
|---|---|---|
| 实现 | `urllib.request` + `json` | 需 `websockets` 等第三方库（破坏零依赖） |
| 时效 | 轮询间隔 60s（自动循环）/ 15s（K 线 TTL） | 实时 tick 级 |
| 可靠性 | 无状态请求，天然幂等 | 需处理断线重连、心跳、序列号 |
| 用途 | 低频交易决策足够（建仓中位耗时 3.5h） | 高频做市/剥头皮才需要 |

**当前节奏的合理性**：本项目是"限价挂单等价格来"的低频策略，60s 轮询完全覆盖决策颗粒度；K 线用 15s TTL 缓存平衡时效与请求量。切 WebSocket 行情只在接入真实高频交易时才值得（且届时框架迁移会一并发生）。

---

## 5. 前端：原生 vs 框架

| 维度 | 原生（已选） | Vue 3 | React |
|---|---|---|---|
| 构建 | 无，改完刷新即生效 | Vite 构建 | Vite 构建 |
| 依赖 | 零 | vue 运行时 + 构建链 | react + 构建链 |
| 状态管理 | `latestStatus` 全局 + 渲染函数 | 响应式 ref/computed | Hooks/状态库 |
| 组件化收益 | 函数划分（renderXxx）已够 | 面板多到函数管理吃力时才有价值 | 同左 |
| 适用判断 | **当前规模最优**（~20 渲染函数，状态量小） | 若迁，选 Vue 3（模板贴近现有 HTML） | 大团队生态才需要 |

**触发迁移条件**：面板数量翻倍、跨组件复杂状态联动、多人协作开发、需要路由/SSR。

---

## 6. 存储：单 JSON 文件 vs SQLite

| 维度 | 单 JSON（已选） | SQLite |
|---|---|---|
| 可读性 | 直接 cat/编辑，可审可导 | 需要 sqlite3 客户端 |
| 并发 | fcntl 文件锁跨进程安全 | 内置事务 |
| 备份 | 文件复制即备份 | dump/restore |
| 规模 | 万级交易记录以内无压力 | 大数据量查询优化 |

**触发迁移条件**：账本超 10 万条记录 / 需要 SQL 聚合分析（此时 reporting 可加 SQLite 只读查询，写入仍可保持 JSON 或换库）。

---

## 7. 技术债与演进路线

| 项 | 当前状态 | 何时处理 |
|---|---|---|
| HTTP 框架 | 手写路由 | 触发 §2.2 条件时迁 FastAPI |
| 前端推送 | SSE | 触发 §3.2 条件时迁 WebSocket |
| 行情源 | REST 轮询 | 接入真实高频交易时 |
| 前端框架 | 原生 | §5 触发条件时 |
| 存储 | JSON | §6 触发条件时 |

**总原则**：所有迁移都遵循「**业务层不动，只换接口层**」——这正是分层架构的回报。`scripts/paper/` 包的策略/风控/执行逻辑与任何框架解耦，换框架时它们原封不动。

---

*配套阅读：架构决策摘要见 [ARCHITECTURE.md](ARCHITECTURE.md) §6；运行逻辑见 [RUNTIME.md](RUNTIME.md)。*
