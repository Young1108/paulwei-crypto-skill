# 贡献指南（CONTRIBUTING）

本文件固化 paulwei-crypto 项目的开发与提交约定。提交代码前请通读。

---

## 1. 提交信息规范（Conventional Commits）

本项目统一使用 [Conventional Commits](https://www.conventionalcommits.org/zh-hans/) 规范。

### 格式

```
<type>(<scope>): <subject>

<body>          ← 可选，多行
```

### type（必填）

| type | 适用场景 | 示例 |
|---|---|---|
| `feat` | 新功能 | `feat(web): 交易终端布局与 K 线周期切换即时响应` |
| `fix` | 缺陷修复 | `fix(market): 缓存 key 未包含 limit 导致数据错乱` |
| `perf` | 性能优化 | `perf(market): kline TTL 缓存降低重复请求延迟` |
| `refactor` | 重构（行为不变） | `refactor(paper): 单体脚本重构为分层包` |
| `docs` | 文档 | `docs: 固化 Conventional Commits 提交规范` |
| `test` | 测试 | `test: 增加 fixture 缓存隔离用例` |
| `chore` | 构建/杂项 | `chore: 更新 .gitignore` |

### scope（可选，影响范围）

| scope | 范围 |
|---|---|
| `web` | 前端（web/） |
| `paper` | 交易引擎包（scripts/paper/） |
| `market` | 行情获取（scripts/paper/market.py） |
| `server` | Web 服务（scripts/paper_server.py） |
| `tests` | 测试 |
| `docs` | 文档 |

### subject 规则

- 祈使句（"做什么"而非"做了什么"）
- ≤ 50 字符，中文可适当放宽
- 不加句号

### body 规则（可选）

- 说明**为什么**改、改了什么
- 关键指标可写入（如性能前后对比）
- 破坏性变更以 `BREAKING CHANGE:` 开头单独成段

### 硬性约定

1. **一条提交只做一件事**：type 与 scope 单一；跨模块改动拆分为多个提交
   （如 `feat(paper): ...` + `feat(web): ...` 分开）
2. 提交前必须通过全量测试（见 §4）
3. 不提交运行数据（`data/`、`scripts/data/`、`.workbuddy/` 已在 .gitignore）

### 真实示例（本项目）

```
feat(web): 交易终端布局与 K 线周期切换即时响应

- 页面顶部新增左右分栏交易终端：左侧 K 线（约 80%），右侧价格信息栏（约 20%），原顶部指标卡并入右栏，渲染逻辑零改动
- K 线后端加 15s TTL 内存缓存（线程安全、fixture 隔离），重复请求 0.83s -> 0.002s
- 周期切换即时反馈：按钮高亮 + 旧数据重绘 + 加载态，请求序号防竞态
- 启动预热常用周期，首次切换即命中缓存
- tests 增至 78 用例（新增 fixture 缓存隔离验证）
```

---

## 2. 分支与推送

- 当前工作流：单人开发，**直接推 `main`**（`git push origin main`）
- 多人协作时：功能分支 `feat/xxx` → PR 合入 `main`，PR 标题同样遵循提交规范
- 推送前先 `git pull --rebase origin main` 保持线性历史

---

## 3. 代码结构约定

### 分层依赖（只允许自上而下，禁止循环）

```
接口层  commands / cli / paper_server
  ↓
报表层  reporting
  ↓
执行层  execution
  ↓
计划层  plan
  ↓
策略层  checklist + strategies/
  ↓
风控层  control
  ↓
数据层  market
  ↓
基础层  constants / utils / state
```

### 新增策略的方法

1. 在 `scripts/paper/strategies/` 下按因子归属放置：
   - 价格/均线/结构 → `price.py`（或 `classic.py`）
   - 资金费率/量能/周线等独立因子 → `factors.py`
   - 多因子组合 → `combo.py`
2. 使用 `base.py` 的公共构件：`_strategy_checklist` / `_wait_payload` / `_placeable_payload`
3. 在 `strategies/__init__.py` 的 `_SETUP_DISPATCH` 注册，并在 `constants.py` 的 `STRATEGY_MODES` / `STRATEGY_MODE_LABELS` 登记
4. 前端 `web/app.js` 的 `STRATEGY_MODE_TEXT` / `STRATEGY_MODE_VALUES` 同步，`web/index.html` 加模式卡片

### 零依赖原则

- 运行时**不引入任何第三方库**（标准库 + 原生前端即可）
- 前端图表全部手绘 canvas，不引外部 JS/CSS
- 新增代码同样遵守

---

## 4. 测试

```bash
python3 -m unittest discover -s tests -q
```

- 所有改动提交前必须跑通全量测试（当前 112 用例）
- **新功能必须带测试**：策略模式加 placeable/wait 用例；接口加解析/边界用例
- 测试风格：`unittest`，禁网络请求（行情用 `PAPER_BOT_MARKET_FIXTURE` / `PAPER_BOT_KLINE_FIXTURE` / `PAPER_BOT_BACKTEST_FIXTURE` 注入）
- fixture 模式不得命中缓存（避免测试间污染）

---

## 5. 文档同步约定

项目有一套**可交付给任意开发者**的文档体系（`docs/`），修改代码必须同步：

| 文档 | 什么时候必须更新 |
|---|---|
| `docs/ARCHITECTURE.md` | 分层/模块/运行时架构、策略体系、数据流、设计决策变化 |
| `docs/RUNTIME.md` | 出单判断链路、自动循环/熔断/机器人模式、Agent 定位变化 |
| `docs/TECH_DECISIONS.md` | 技术栈/框架/推送方式选型变化（如迁 FastAPI、切 WebSocket） |
| `docs/DATA_MODEL.md` | 账本字段、settings、Plan/Order/Position/Trade 结构、迁移逻辑变化 |
| `docs/API.md` | 新增/修改/删除 HTTP 端点、SSE 事件格式、响应结构变化 |
| `docs/DEPLOYMENT.md` | 启动方式、常驻方案、环境变量、故障排查相关内容变化 |
| `docs/CHANGELOG.md` | **每次有用户可见改动**（新功能/修复/重构/文档），按日期分组追加一条 |
| `README.md` | 核心特性、快速开始、CLI/API 表、测试数（与 `tests/` 实际用例数一致） |

**硬性约定**：

1. 改架构/数据/API/部署行为后，文档不同步 = 提交不完整，不得合入
2. `CHANGELOG.md` 每次提交（含文档提交）都应追加；`docs:` 类型提交改文档本身时也要更新 CHANGELOG
3. 测试用例数变化时，同步 README 与 CONTRIBUTING 中写死的数字

---

## 6. 本地开发与部署

```bash
# 启动 Web 服务（前端静态文件实时读磁盘，改 web/ 无需重启）
python3 scripts/paper_server.py --host 127.0.0.1 --port 8787

# 常驻部署（macOS launchd，开机自启 + 崩溃拉起）
bash scripts/install_launch_agent.sh

# 停止常驻服务
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.paulwei.paper-server.plist
```

- 修改后端（`scripts/paper/*.py`、`paper_server.py`）后需重启服务生效
- 修改前端（`web/`）即时生效，无需重启
- 隔离测试账本：`--state-path /tmp/xxx.json`
