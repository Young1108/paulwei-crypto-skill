# 部署与运维文档（DEPLOYMENT）

> 面向接手的开发者与部署者。本文档覆盖本地开发启动、macOS 常驻部署、进程管理、故障排查与升级流程。

---

## 1. 环境要求

| 项 | 要求 |
|---|---|
| Python | 3.8+（开发用 3.13 验证；代码仅用标准库） |
| 网络 | 可访问 `contract.mexc.com`（MEXC 合约公共 API）；如受限需配置代理（见 README「代理说明」） |
| 系统 | 任意平台可跑；macOS 常驻方案仅限 macOS |
| 依赖 | **零第三方依赖**，无需 pip install，无需 API Key |

## 2. 快速启动

```bash
# 1. 初始化 500U 模拟账户（首次）
python3 scripts/paper_bot.py init --balance 500

# 2. 启动 Web 控制台
python3 scripts/paper_server.py --host 127.0.0.1 --port 8787

# 3. 浏览器打开
open http://127.0.0.1:8787
```

指定独立演练账本：

```bash
python3 scripts/paper_server.py --host 127.0.0.1 --port 8787 --state-path /tmp/btc-paper-demo.json
```

环境变量：

| 变量 | 作用 |
|---|---|
| `PAPER_BOT_STATE_PATH` | 覆盖默认账本路径 |
| `PAPER_BOT_MARKET_FIXTURE` | 行情 fixture 路径（测试/离线用） |
| `PAPER_BOT_KLINE_FIXTURE` | K 线 fixture 路径（测试用） |
| `PAPER_BOT_MARKET_FIXTURE` | 市场分析 fixture（测试用） |

## 3. 常驻部署（macOS launchd）

### 3.1 前置：生成 plist

`~/Library/LaunchAgents/com.paulwei.paper-server.plist` 关键配置：

```xml
<key>RunAtLoad</key><true/>                       <!-- 登录自启 -->
<key>KeepAlive</key><true/>                       <!-- 崩溃自动拉起 -->
<key>ProgramArguments</key>
<string>/path/to/python3</string>
<string>/path/to/scripts/paper_server.py</string>
<string>--host</string><string>127.0.0.1</string>
<string>--port</string><string>8787</string>
<key>StandardOutPath</key><string>/tmp/paper-bot/server.log</string>
<key>StandardErrorPath</key><string>/tmp/paper-bot/server.log</string>
```

> 注意：`ProgramArguments` 必须使用**绝对路径**，且 python3 用绝对路径（如 `/Users/<你>/.workbuddy/binaries/python/versions/3.13.12/bin/python3`）。

### 3.2 注册

```bash
bash scripts/install_launch_agent.sh
```

脚本执行：`launchctl bootout`（清旧）→ `launchctl bootstrap`（注册并启动）→ 打印 `state = running` 与 `pid`。

### 3.3 管理命令

```bash
# 查看服务状态
launchctl print gui/$(id -u)/com.paulwei.paper-server | grep -E "state =|pid ="

# 停止服务（不再常驻）
launchctl bootout gui/$(id -u) ~/Library/LaunchAgents/com.paulwei.paper-server.plist

# 临时停进程（launchd 会自动拉起）——用于重启加载新代码
kill -9 $(lsof -nP -iTCP:8787 -sTCP:LISTEN -t)

# 卸载（删除 plist）
rm ~/Library/LaunchAgents/com.paulwei.paper-server.plist
```

### 3.4 日志

```bash
tail -f /tmp/paper-bot/server.log
```

---

## 4. 升级流程（git pull 后）

```bash
# 1. 拉最新代码
git pull origin main

# 2. 跑测试确认健康
python3 -m unittest discover -s tests -q

# 3. 重启服务加载新代码
#    - launchd 托管：kill 掉进程，launchd 自动拉起新代码
#    - 前台运行：Ctrl+C 后重新执行启动命令
kill -9 $(lsof -nP -iTCP:8787 -sTCP:LISTEN -t) && sleep 3 && \
  launchctl print gui/$(id -u)/com.paulwei.paper-server | grep "pid ="

# 4. 验证
curl -s http://127.0.0.1:8787/api/health
```

> **前端改动无需重启**：静态文件实时读磁盘，刷新浏览器即生效。
> **后端改动必须重启**：Python 代码进程内不热加载。

---

## 5. 故障排查

### 5.1 网页打不开 / 连不上（最常发生）

**根因**：`paper_server.py` 进程没在运行（会话结束被回收、机器重启未自启、端口被占）。

```bash
# 1. 查端口监听
lsof -nP -iTCP:8787 -sTCP:LISTEN
# 无输出 → 服务没起

# 2. 查服务状态（launchd）
launchctl print gui/$(id -u)/com.paulwei.paper-server | grep -E "state =|last exit code"

# 3. 前台起一次看日志
python3 scripts/paper_server.py --host 127.0.0.1 --port 8787

# 4. 修复
#   - 未常驻：用 §3 注册 launchd
#   - 机器重启后消失：确认 plist 存在且 RunAtLoad=true
```

### 5.2 端口被占用（Address already in use）

```bash
lsof -nP -iTCP:8787 -sTCP:LISTEN -t | xargs kill -9
# launchd 托管时它会自动拉起；不要反复手动起，会冲突
```

### 5.3 status 报 "Paper state not initialized"

账本不存在（首次运行）或路径错误：

```bash
python3 scripts/paper_bot.py init --balance 500        # 默认路径初始化
# 或检查是否误传了 --state-path / PAPER_BOT_STATE_PATH
```

> 历史坑：重构期曾因 `Path(__file__).parents` 层级错误导致账本路径指向不存在的 `scripts/data/`；如遇此症状先检查 `scripts/paper/constants.py` 的 `ROOT_DIR = Path(__file__).resolve().parents[2]`。

### 5.4 行情拿不到 / 扫描一直观望

```bash
# 直接测 MEXC 连通性
python3 -c "import urllib.request,json; print(json.load(urllib.request.urlopen('https://contract.mexc.com/api/v1/contract/ticker?symbol=BTC_USDT'))['ok'])"
# False / 超时 → 网络问题：检查代理配置（HTTPS_PROXY）与 MEXC 可达性
```

### 5.5 自动运行不工作 / 熔断

- 状态栏看 `halt_reason`（连续错误熔断）；`/api/auto/reset` 或前端「重置熔断」恢复
- 连续错误多为行情源失败（5.4）或账本锁冲突
- 确认 `preflight` 自检通过后再启动

### 5.6 K 线图空白 / 周期切换慢

- 空白：`/api/klines?interval=Min60&limit=5` 直接测；后端 15s TTL 缓存，首次请求有 ~1s 网络延迟属正常
- 慢：确认服务运行的是最新代码（缓存优化在 `market.mexc_klines`）

---

## 6. 数据备份与恢复

- **自动备份**：每次 `init`（重置账户）前，旧账本自动复制到 `data/backups/`，保留最近 20 份
- **手动备份**：`cp data/paper_state.json data/backups/手动-$(date +%Y%m%d).json`
- **恢复**：把备份文件拷回 `data/paper_state.json` 后重启服务
- **Bench 账本**：`data/bench/*.json` 独立于主账本，删除即重置某策略对比数据

---

## 7. 运维红线

1. **只监听回环地址**（默认 `127.0.0.1`），不要把 8787 暴露公网。腾讯云部署使用 [systemd 与 nginx HTTPS 部署指南](../deploy/README.md)，启用 `--behind-nginx` 和 `PAPER_AUTH_USER`、`PAPER_AUTH_PASSWORD_HASH`。
2. **不要**把 `data/`（账本/备份/bench）提交到 git（已在 `.gitignore`）
3. 修改 `constants.py` 路径解析后，务必验证 `DEFAULT_STATE_PATH` / `ANALYZE_SCRIPT` 存在
4. launchd 场景下**不要**用 `nohup`/`&` 后台手动起服务，两套机制会互相打架
