#!/usr/bin/env python3
"""
BTC Paper 合约机器人本地 Web 控制台。

仅提供本地 paper 模拟 API，不连接真实账户，不读取或保存任何 API Key。
"""

import argparse
import json
import mimetypes
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from types import SimpleNamespace
from urllib.parse import urlparse, parse_qs

import paper_auth
import paper_bot


ROOT_DIR = Path(__file__).resolve().parents[1]
WEB_DIR = ROOT_DIR / "web"
DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 8787
DEFAULT_AUTO_TICK_INTERVAL_SECONDS = 60
MIN_AUTO_TICK_INTERVAL_SECONDS = 5
MAX_AUTO_TICK_INTERVAL_SECONDS = 3600
AUTO_MODES = {"tick", "scan"}
# 多策略对比（策略实验室）：默认并行的策略子集（独立账本，自动出单+自动挂单）。
BENCH_DEFAULT_STRATEGIES = ["meanrev", "trend", "breakout", "funding", "combo"]
BENCH_DEFAULT_INTERVAL_SECONDS = 300
MAX_AUTO_CONSECUTIVE_ERRORS = 3
MIN_AUTO_CONSECUTIVE_ERRORS = 1
MAX_AUTO_CONSECUTIVE_ERRORS_LIMIT = 10
PAPER_OPERATION_LOCK = threading.RLock()


def json_bytes(payload):
    return json.dumps(payload, ensure_ascii=False, indent=2).encode("utf-8")


def export_state_payload(state_path=None):
    path = Path(state_path).expanduser().resolve() if state_path else paper_bot.DEFAULT_STATE_PATH
    with paper_bot.state_file_lock(path):
        state = paper_bot.load_state(path)
    return {
        "ok": True,
        "command": "export/state",
        "paper_only": True,
        "schema_version": 1,
        "generated_at": paper_bot.utc_now(),
        "ledger": state,
    }


def backup_index_payload(state_path=None):
    path = Path(state_path).expanduser().resolve() if state_path else paper_bot.DEFAULT_STATE_PATH
    args = SimpleNamespace(state_path=str(path))
    return paper_bot.command_backups(args)


# SSE 状态变更通知：任何写操作后置位，/api/events 事件流立即推送最新状态。
_state_dirty = threading.Event()


def notify_state_changed():
    _state_dirty.set()


def run_paper_command(func, args):
    path = paper_bot.state_path_from_args(args)
    try:
        with PAPER_OPERATION_LOCK:
            with paper_bot.state_file_lock(path):
                return func(args)
    finally:
        notify_state_changed()


def validate_auto_interval(value):
    try:
        interval = float(value)
    except (TypeError, ValueError) as exc:
        raise paper_bot.PaperBotError("auto tick interval must be numeric.") from exc
    if interval < MIN_AUTO_TICK_INTERVAL_SECONDS:
        raise paper_bot.PaperBotError(
            f"auto tick interval must be >= {MIN_AUTO_TICK_INTERVAL_SECONDS} seconds."
        )
    if interval > MAX_AUTO_TICK_INTERVAL_SECONDS:
        raise paper_bot.PaperBotError(
            f"auto tick interval must be <= {MAX_AUTO_TICK_INTERVAL_SECONDS} seconds."
        )
    return interval


def validate_auto_mode(value):
    mode = str(value or "tick").strip().lower()
    if mode not in AUTO_MODES:
        raise paper_bot.PaperBotError("auto mode must be tick or scan.")
    return mode


def validate_auto_max_consecutive_errors(value):
    try:
        count = int(value)
    except (TypeError, ValueError) as exc:
        raise paper_bot.PaperBotError("auto max consecutive errors must be an integer.") from exc
    if count < MIN_AUTO_CONSECUTIVE_ERRORS:
        raise paper_bot.PaperBotError(
            f"auto max consecutive errors must be >= {MIN_AUTO_CONSECUTIVE_ERRORS}."
        )
    if count > MAX_AUTO_CONSECUTIVE_ERRORS_LIMIT:
        raise paper_bot.PaperBotError(
            f"auto max consecutive errors must be <= {MAX_AUTO_CONSECUTIVE_ERRORS_LIMIT}."
        )
    return count


def failed_preflight_messages(preflight_payload):
    messages = []
    for check in preflight_payload.get("checks", []):
        if check.get("status") != "fail":
            continue
        message = f"{check.get('name')}: {check.get('message')}"
        remediation = check.get("remediation")
        if remediation:
            message += f"；处理建议：{remediation}"
        messages.append(message)
    return messages


def auto_place_if_placeable(state_path, scan_payload):
    """全自动闭环核心：scan 产出可挂单草案时自动确认挂单。

    返回 place 结果（标记 auto_confirmed），无草案或已占用时返回 None。
    调用方需保证在 PAPER_OPERATION_LOCK 上下文内。
    """
    proposal = scan_payload.get("proposal", scan_payload) if isinstance(scan_payload, dict) else {}
    if not isinstance(proposal, dict):
        return None
    plan = proposal.get("plan")
    if proposal.get("status") != "placeable" or not plan or not plan.get("plan_id"):
        return None
    place_args = SimpleNamespace(state_path=state_path, plan_id=plan["plan_id"])
    try:
        result = paper_bot.command_place(place_args)
    except paper_bot.PaperBotError:
        return None
    result = dict(result or {})
    result["auto_confirmed"] = True
    result["status"] = "auto_placed"
    return result


class AutoTickController:
    """本地 paper 自动 tick 控制器，只调用模拟账本，不触达真实交易接口。"""

    def __init__(self, tick_func=None, scan_func=None, default_interval=DEFAULT_AUTO_TICK_INTERVAL_SECONDS):
        self.tick_func = tick_func or paper_bot.command_tick
        self.scan_func = scan_func or paper_bot.command_scan
        self.state_path = None
        self.mode = "tick"
        self.scan_symbol = paper_bot.SUPPORTED_SYMBOL
        self.scan_side = "short"
        self.scan_risk_pct = paper_bot.STANDARD_RISK_PCT
        self.scan_leverage = paper_bot.MAX_LEVERAGE
        self.interval_seconds = float(default_interval)
        self.auto_confirm = False
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread = None
        self.started_at = None
        self.stopped_at = None
        self.last_tick_at = None
        self.last_success_at = None
        self.last_error_at = None
        self.last_error = None
        self.last_result_status = None
        self.tick_count = 0
        self.error_count = 0
        self.consecutive_error_count = 0
        self.max_consecutive_errors = MAX_AUTO_CONSECUTIVE_ERRORS
        self.halted_at = None
        self.halt_reason = None

    def set_state_path(self, state_path):
        with self._lock:
            self.state_path = str(Path(state_path).expanduser().resolve()) if state_path else None

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self):
        with self._lock:
            return {
                "running": self.is_running(),
                "interval_seconds": self.interval_seconds,
                "started_at": self.started_at,
                "stopped_at": self.stopped_at,
                "last_tick_at": self.last_tick_at,
                "last_success_at": self.last_success_at,
                "last_error_at": self.last_error_at,
                "last_error": self.last_error,
                "last_result_status": self.last_result_status,
                "tick_count": self.tick_count,
                "error_count": self.error_count,
                "consecutive_error_count": self.consecutive_error_count,
                "max_consecutive_errors": self.max_consecutive_errors,
                "halted_at": self.halted_at,
                "halt_reason": self.halt_reason,
                "state_path": self.state_path,
                "mode": self.mode,
                "auto_confirm": self.auto_confirm,
                "scan_symbol": self.scan_symbol,
                "scan_side": self.scan_side,
                "scan_risk_pct": self.scan_risk_pct,
                "scan_leverage": self.scan_leverage,
            }

    def start(
        self,
        interval_seconds=None,
        mode=None,
        scan_symbol=None,
        scan_side=None,
        scan_risk_pct=None,
        scan_leverage=None,
        max_consecutive_errors=None,
        auto_confirm=None,
    ):
        with self._lock:
            if self.is_running():
                snapshot = self.snapshot()
                snapshot["status"] = "already_running"
                return snapshot

            if interval_seconds is not None:
                self.interval_seconds = float(interval_seconds)
            if mode is not None:
                self.mode = validate_auto_mode(mode)
            if auto_confirm is not None:
                self.auto_confirm = bool(auto_confirm)
            if scan_symbol is not None:
                self.scan_symbol = paper_bot.normalize_symbol(str(scan_symbol))
            if scan_side is not None:
                if scan_side != "short":
                    raise paper_bot.PaperBotError("auto scan only supports short.")
                self.scan_side = scan_side
            if scan_risk_pct is not None:
                self.scan_risk_pct = float(scan_risk_pct)
            if scan_leverage is not None:
                paper_bot.validate_leverage(float(scan_leverage))
                self.scan_leverage = float(scan_leverage)
            if max_consecutive_errors is not None:
                self.max_consecutive_errors = validate_auto_max_consecutive_errors(max_consecutive_errors)
            self._stop_event.clear()
            self.started_at = paper_bot.utc_now()
            self.stopped_at = None
            self.last_error = None
            self.consecutive_error_count = 0
            self.halted_at = None
            self.halt_reason = None
            self._thread = threading.Thread(target=self._run_loop, name="paper-auto-tick", daemon=True)
            self._thread.start()
            snapshot = self.snapshot()
            snapshot["status"] = "started"
            notify_state_changed()
            return snapshot

    def stop(self):
        with self._lock:
            thread = self._thread
            if not thread or not thread.is_alive():
                self.stopped_at = self.stopped_at or paper_bot.utc_now()
                snapshot = self.snapshot()
                snapshot["status"] = "already_stopped"
                return snapshot
            self._stop_event.set()

        thread.join(timeout=2)
        with self._lock:
            if not thread.is_alive():
                self._thread = None
            self.stopped_at = paper_bot.utc_now()
            snapshot = self.snapshot()
            snapshot["status"] = "stopped"
            notify_state_changed()
            return snapshot

    def reset_halt(self):
        with self._lock:
            was_halted = bool(self.halted_at)
            had_error_state = bool(self.last_error or self.consecutive_error_count)
            self.consecutive_error_count = 0
            self.halted_at = None
            self.halt_reason = None
            self.last_error = None
            self.last_result_status = "reset"
            snapshot = self.snapshot()
            snapshot["status"] = "reset"
            snapshot["was_halted"] = was_halted
            snapshot["cleared_error_state"] = was_halted or had_error_state
            return snapshot

    def tick_once(self):
        tick_started_at = paper_bot.utc_now()
        try:
            with self._lock:
                mode = self.mode
                args = SimpleNamespace(
                    state_path=self.state_path,
                    symbol=self.scan_symbol,
                    side=self.scan_side,
                    risk_pct=self.scan_risk_pct,
                    leverage=self.scan_leverage,
                )
            with PAPER_OPERATION_LOCK:
                if mode == "scan":
                    payload = self.scan_func(args)
                    if self.auto_confirm:
                        placed = self._auto_place(args, payload)
                        if placed is not None:
                            payload = placed
                else:
                    payload = self.tick_func(args)
        except Exception as exc:  # noqa: BLE001 - 自动循环必须记录错误并继续运行。
            with self._lock:
                self.last_tick_at = tick_started_at
                self.last_error_at = paper_bot.utc_now()
                self.last_error = str(exc)
                self.error_count += 1
                self.consecutive_error_count += 1
                if self.consecutive_error_count >= self.max_consecutive_errors:
                    self.halted_at = paper_bot.utc_now()
                    self.stopped_at = self.halted_at
                    self.halt_reason = (
                        f"连续 {self.consecutive_error_count} 次自动运行错误，已停止自动循环。"
                    )
                    self.last_result_status = "halted_error"
                    self._stop_event.set()
                else:
                    self.last_result_status = "error"
            return {"ok": False, "error": str(exc)}

        with self._lock:
            self.last_tick_at = tick_started_at
            self.last_success_at = paper_bot.utc_now()
            self.last_error = None
            self.consecutive_error_count = 0
            self.tick_count += 1
            self.last_result_status = (
                payload.get("status")
                or payload.get("proposal", {}).get("status")
                or payload.get("command", "ok")
            )
        notify_state_changed()
        return payload

    def _auto_place(self, args, scan_payload):
        """全自动闭环：scan 产出可挂单草案时自动确认挂单。"""
        return auto_place_if_placeable(args.state_path, scan_payload)

    def _run_loop(self):
        while not self._stop_event.is_set():
            self.tick_once()
            self._stop_event.wait(self.interval_seconds)


class BenchController:
    """多策略并行对比（策略实验室）：每个策略独立模拟账本，自动 scan + 自动挂单。

    不同策略在独立账户上跑出真实战绩，直接为复盘归因提供对比数据。
    单策略失败不影响其他策略；运行间隔可配。
    """

    def __init__(self, default_interval=BENCH_DEFAULT_INTERVAL_SECONDS):
        self.interval_seconds = float(default_interval)
        self.strategies = []
        self.risk_pct = paper_bot.STANDARD_RISK_PCT
        self.leverage = paper_bot.MAX_LEVERAGE
        self._lock = threading.RLock()
        self._stop_event = threading.Event()
        self._thread = None
        self.started_at = None
        self.stopped_at = None
        self.last_run_at = None
        self.run_count = 0
        self.error_count = 0
        self.per_strategy = {}

    def bench_dir(self):
        return Path(__file__).resolve().parents[1] / "data" / "bench"

    def strategy_state_path(self, mode):
        return self.bench_dir() / f"{mode}.json"

    def is_running(self):
        return self._thread is not None and self._thread.is_alive()

    def snapshot(self):
        with self._lock:
            return {
                "running": self.is_running(),
                "interval_seconds": self.interval_seconds,
                "strategies": list(self.strategies),
                "risk_pct": self.risk_pct,
                "leverage": self.leverage,
                "started_at": self.started_at,
                "stopped_at": self.stopped_at,
                "last_run_at": self.last_run_at,
                "run_count": self.run_count,
                "error_count": self.error_count,
                "results": self._results(),
            }

    def _results(self):
        results = []
        for mode in self.strategies:
            info = self.per_strategy.get(mode, {})
            entry = {
                "strategy_mode": mode,
                "last_status": info.get("last_status"),
                "last_reason": info.get("last_reason"),
                "last_run_at": info.get("last_run_at"),
                "error": info.get("error"),
            }
            path = self.strategy_state_path(mode)
            try:
                with paper_bot.state_file_lock(path):
                    state = paper_bot.load_state(path)
                perf = paper_bot.performance_summary(state)
                entry.update({
                    "equity": state.get("equity"),
                    "trade_count": perf.get("trade_count", 0),
                    "win_rate_pct": perf.get("win_rate_pct", 0.0),
                    "net_pnl_usdt": perf.get("net_pnl_usdt", 0.0),
                    "realized_pnl_usdt": perf.get("realized_pnl_usdt", 0.0),
                    "has_position": paper_bot.active_position(state) is not None,
                    "open_orders": len(paper_bot.active_entry_orders(state)),
                })
            except paper_bot.PaperBotError as exc:
                entry["error"] = entry.get("error") or str(exc)
            results.append(entry)
        return results

    def start(self, strategies=None, interval_seconds=None, risk_pct=None, leverage=None):
        with self._lock:
            if self.is_running():
                snapshot = self.snapshot()
                snapshot["status"] = "already_running"
                return snapshot
            if strategies:
                normalized = []
                for raw in strategies:
                    mode = paper_bot.validate_strategy_mode(str(raw))
                    if mode not in normalized:
                        normalized.append(mode)
                self.strategies = normalized
            if interval_seconds is not None:
                self.interval_seconds = validate_auto_interval(interval_seconds)
            if risk_pct is not None:
                self.risk_pct = float(risk_pct)
            if leverage is not None:
                paper_bot.validate_leverage(float(leverage))
                self.leverage = float(leverage)
            if not self.strategies:
                self.strategies = list(BENCH_DEFAULT_STRATEGIES)
            self.bench_dir().mkdir(parents=True, exist_ok=True)
            self._stop_event.clear()
            self.started_at = paper_bot.utc_now()
            self.stopped_at = None
            self.error_count = 0
            self.run_count = 0
            self.per_strategy = {}
            self._thread = threading.Thread(target=self._run_loop, name="paper-bench", daemon=True)
            self._thread.start()
            snapshot = self.snapshot()
            snapshot["status"] = "started"
            notify_state_changed()
            return snapshot

    def stop(self):
        with self._lock:
            thread = self._thread
            if not thread or not thread.is_alive():
                self.stopped_at = self.stopped_at or paper_bot.utc_now()
                snapshot = self.snapshot()
                snapshot["status"] = "already_stopped"
                return snapshot
            self._stop_event.set()
        thread.join(timeout=2)
        with self._lock:
            self.stopped_at = paper_bot.utc_now()
            snapshot = self.snapshot()
            snapshot["status"] = "stopped"
            notify_state_changed()
            return snapshot

    def _ensure_state(self, mode):
        path = self.strategy_state_path(mode)
        if not path.exists():
            init_args = SimpleNamespace(balance=paper_bot.DEFAULT_BALANCE, state_path=str(path))
            paper_bot.command_init(init_args)
        return path

    def _run_strategy_once(self, mode):
        info = self.per_strategy.setdefault(mode, {})
        path = self._ensure_state(mode)
        args = SimpleNamespace(
            state_path=str(path),
            symbol=paper_bot.SUPPORTED_SYMBOL,
            side="short",
            risk_pct=self.risk_pct,
            leverage=self.leverage,
            force=False,
        )
        payload = paper_bot.command_scan(args)
        placed = auto_place_if_placeable(str(path), payload)
        if placed:
            info["last_status"] = "auto_placed"
            info["last_reason"] = "自动确认挂单"
        else:
            proposal = payload.get("proposal", {}) if isinstance(payload, dict) else {}
            info["last_status"] = proposal.get("status") or payload.get("status")
            info["last_reason"] = proposal.get("reason")
        info["last_run_at"] = paper_bot.utc_now()
        info["error"] = None
        return payload

    def _run_loop(self):
        while not self._stop_event.is_set():
            for mode in list(self.strategies):
                if self._stop_event.is_set():
                    break
                path = self.strategy_state_path(mode)
                try:
                    with PAPER_OPERATION_LOCK:
                        with paper_bot.state_file_lock(path):
                            self._run_strategy_once(mode)
                    self.run_count += 1
                except Exception as exc:  # noqa: BLE001 - 单策略失败不影响其他策略
                    with self._lock:
                        info = self.per_strategy.setdefault(mode, {})
                        info["error"] = str(exc)
                        info["last_run_at"] = paper_bot.utc_now()
                        self.error_count += 1
            self.last_run_at = paper_bot.utc_now()
            notify_state_changed()
            self._stop_event.wait(self.interval_seconds)


AUTO_TICK = AutoTickController()
BENCH = BenchController()


class PaperRequestHandler(BaseHTTPRequestHandler):
    server_version = "PaperBotHTTP/1.0"

    @property
    def auth(self):
        return self.server.auth

    def redirect(self, path):
        self.send_response(303)
        self.send_header("Location", path)
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

    def authorized(self, path):
        if not self.auth or self.auth.valid(self.headers):
            return True
        if path.startswith("/api/") or path == "/logout":
            self.send_json({"ok": False, "error": "请先登录"}, status=401)
        else:
            self.redirect("/login")
        return False

    def login(self):
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 8192:
                raise ValueError
            fields = parse_qs(self.rfile.read(length).decode(), max_num_fields=2)
        except ValueError:
            self.send_json({"ok": False, "error": "表单无效"}, status=400)
            return
        ip = self.client_address[0]
        if self.auth.behind_nginx:
            ip = self.headers.get("X-Real-IP", ip)
        status, token = self.auth.login(ip, fields.get("username", [""])[0], fields.get("password", [""])[0])
        if token:
            self.auth.logout(self.headers)
            self.send_json({"ok": True}, extra_headers={"Set-Cookie": self.auth.cookie(token)})
        else:
            self.send_json({"ok": False, "error": "登录失败"}, status=status)

    def log_message(self, fmt, *args):
        sys.stderr.write("[paper-server] " + fmt % args + "\n")

    def send_json(self, payload, status=200, extra_headers=None):
        body = json_bytes(payload)
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        if not self.auth:
            self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:%s" % self.server.server_port)
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
        for key, value in (extra_headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def send_static(self, path):
        if path == "/":
            path = "/index.html"
        relative = path.lstrip("/")
        file_path = (WEB_DIR / relative).resolve()
        if WEB_DIR.resolve() not in file_path.parents or not file_path.is_file():
            self.send_json({"ok": False, "error": "not found"}, status=404)
            return
        content_type = mimetypes.guess_type(file_path.name)[0] or "application/octet-stream"
        body = file_path.read_bytes()
        if self.auth and file_path.name == "index.html":
            body = body.replace(b'id="logout" hidden', b'id="logout"')
        self.send_response(200)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def read_json_body(self):
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        raw_body = self.rfile.read(length).decode("utf-8")
        try:
            return json.loads(raw_body)
        except json.JSONDecodeError as exc:
            raise paper_bot.PaperBotError("invalid JSON body") from exc

    def state_path(self):
        return getattr(self.server, "paper_state_path", None)

    def do_OPTIONS(self):
        if self.auth:
            self.send_error(405)
            return
        self.send_response(204)
        self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:%s" % self.server.server_port)
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.end_headers()

    def do_GET(self):
        parsed = urlparse(self.path)
        if parsed.path == "/login":
            if self.auth and not self.auth.valid(self.headers):
                self.send_static("/login.html")
            else:
                self.redirect("/")
            return
        if parsed.path not in ("/styles.css", "/login.js") and not self.authorized(parsed.path):
            return
        if parsed.path == "/api/status":
            self.handle_api("status", {})
            return
        if parsed.path == "/api/health":
            self.send_json({
                "ok": True,
                "mode": "paper",
                "exchange": "mexc",
                "auto_tick": AUTO_TICK.snapshot()
            })
            return
        if parsed.path == "/api/export/state":
            try:
                self.send_json(
                    export_state_payload(self.state_path()),
                    extra_headers={"Content-Disposition": 'attachment; filename="paper_state_export.json"'},
                )
            except paper_bot.PaperBotError as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=400)
            return
        if parsed.path == "/api/backups":
            self.send_json(backup_index_payload(self.state_path()))
            return
        if parsed.path == "/api/settings":
            self.handle_api("settings", {})
            return
        if parsed.path == "/api/preflight":
            self.handle_api("preflight", {})
            return
        if parsed.path == "/api/klines":
            params = parse_qs(parsed.query)
            interval = params.get("interval", ["Min60"])[0]
            limit = params.get("limit", ["120"])[0]
            try:
                self.send_json(paper_bot.mexc_klines(interval, limit))
            except paper_bot.PaperBotError as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=400)
            return
        if parsed.path == "/api/events":
            self.handle_events()
            return
        if parsed.path == "/api/bench/status":
            self.send_json({"ok": True, "command": "bench/status", "bench": BENCH.snapshot()})
            return
        if parsed.path == "/api/backtest":
            self.handle_backtest(parse_qs(parsed.query))
            return
        if parsed.path == "/api/tutor/config":
            self.send_json(paper_bot.tutor_status())
            return
        if parsed.path == "/api/reviews":
            self.handle_api("reviews", {})
            return
        self.send_static(parsed.path)

    def _status_snapshot(self):
        args = SimpleNamespace(state_path=self.state_path(), no_market=False)
        try:
            with PAPER_OPERATION_LOCK:
                with paper_bot.state_file_lock(paper_bot.state_path_from_args(args)):
                    return paper_bot.command_status(args)
        except paper_bot.PaperBotError:
            return {"ok": False, "error": "Paper state not initialized."}

    def handle_backtest(self, params):
        """历史回测：拉历史 K 线 → 全策略回测 → 返回统计排行（含抽样曲线与逐笔交易）。"""
        try:
            interval = params.get("interval", ["Min60"])[0]
            days = params.get("days", ["30"])[0]
            raw_modes = params.get("modes", [None])[0]
            modes = [m.strip() for m in raw_modes.split(",") if m.strip()] if raw_modes else None
            klines = paper_bot.fetch_history_klines(interval, days)
            results = paper_bot.backtest_all(klines, modes=modes, include_trades=True)
            # 权益曲线抽样（前端画图 120 点足够）
            for result in results:
                curve = result.pop("equity_curve", None)
                if curve and len(curve) > 120:
                    step = len(curve) / 120
                    result["equity_curve"] = [curve[int(i * step)] for i in range(120)]
                else:
                    result["equity_curve"] = curve or []
            self.send_json({
                "ok": True,
                "command": "backtest",
                "interval": interval,
                "days": days,
                "results": results,
            })
        except paper_bot.PaperBotError as exc:
            self.send_json({"ok": False, "error": str(exc)}, status=400)

    def handle_events(self):
        """SSE 事件流：状态变更立即推送，2 秒心跳兜底。前端 EventSource 订阅。"""
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "keep-alive")
        if not self.auth:
            self.send_header("Access-Control-Allow-Origin", "http://127.0.0.1:%s" % self.server.server_port)
        self.end_headers()
        try:
            while True:
                _state_dirty.wait(timeout=2.0)
                _state_dirty.clear()
                if self.auth and not self.auth.valid(self.headers):
                    self.close_connection = True
                    return
                payload = self._status_snapshot()
                # A market request can outlast the session.
                if self.auth and not self.auth.valid(self.headers):
                    self.close_connection = True
                    return
                data = json.dumps({"type": "status", "payload": payload}, ensure_ascii=False)
                self.wfile.write(f"data: {data}\n\n".encode("utf-8"))
                self.wfile.flush()
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass
        except Exception:  # noqa: BLE001 - SSE 流断开属正常，静默结束
            pass

    def do_POST(self):
        parsed = urlparse(self.path)
        if parsed.path != "/login" and not self.authorized(parsed.path):
            return
        if self.headers.get("X-Paper-CSRF") != "1":
            self.send_json({"ok": False, "error": "CSRF 校验失败"}, status=403)
            return
        if self.auth:
            if parsed.path == "/login":
                self.login()
                return
            if parsed.path == "/logout":
                self.auth.logout(self.headers)
                self.send_json({"ok": True}, extra_headers={"Set-Cookie": self.auth.cookie("")})
                return
        if not parsed.path.startswith("/api/"):
            self.send_json({"ok": False, "error": "not found"}, status=404)
            return
        try:
            payload = self.read_json_body()
            self.handle_api(parsed.path[len("/api/"):], payload)
        except paper_bot.PaperBotError as exc:
            self.send_json({"ok": False, "error": str(exc)}, status=400)
        except Exception as exc:  # noqa: BLE001 - HTTP 边界统一转 JSON。
            self.send_json({"ok": False, "error": f"internal error: {exc}"}, status=500)

    def handle_api(self, action, payload):
        try:
            if action == "init":
                args = SimpleNamespace(
                    balance=float(payload.get("balance", paper_bot.DEFAULT_BALANCE)),
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_init, args))
                return
            if action == "propose":
                args = SimpleNamespace(
                    symbol=str(payload.get("symbol", "BTCUSDT")),
                    side=str(payload.get("side", "short")),
                    risk_pct=float(payload.get("risk_pct", paper_bot.STANDARD_RISK_PCT)),
                    leverage=float(payload.get("leverage", paper_bot.MAX_LEVERAGE)),
                    force=bool(payload.get("force", False)),
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_propose, args))
                return
            if action == "place":
                plan_id = str(payload.get("plan_id", "")).strip()
                if not plan_id:
                    raise paper_bot.PaperBotError("plan_id is required")
                args = SimpleNamespace(plan_id=plan_id, state_path=self.state_path())
                self.send_json(run_paper_command(paper_bot.command_place, args))
                return
            if action == "pause":
                args = SimpleNamespace(
                    reason=str(payload.get("reason", "manual_pause")).strip() or "manual_pause",
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_pause, args))
                return
            if action == "resume":
                args = SimpleNamespace(
                    reason=str(payload.get("reason", "manual_resume")).strip() or "manual_resume",
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_resume, args))
                return
            if action == "cancel":
                args = SimpleNamespace(
                    all=bool(payload.get("all", False)),
                    plan_id=str(payload.get("plan_id", "")).strip() or None,
                    order_id=str(payload.get("order_id", "")).strip() or None,
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_cancel, args))
                return
            if action == "tick":
                args = SimpleNamespace(state_path=self.state_path())
                self.send_json(run_paper_command(paper_bot.command_tick, args))
                return
            if action == "scan":
                args = SimpleNamespace(
                    symbol=str(payload.get("symbol", "BTCUSDT")),
                    side=str(payload.get("side", "short")),
                    risk_pct=float(payload.get("risk_pct", paper_bot.STANDARD_RISK_PCT)),
                    leverage=float(payload.get("leverage", paper_bot.MAX_LEVERAGE)),
                    force=bool(payload.get("force", False)),
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_scan, args))
                return
            if action == "status":
                args = SimpleNamespace(state_path=self.state_path(), no_market=bool(payload.get("no_market", False)))
                status_payload = run_paper_command(paper_bot.command_status, args)
                status_payload["auto_tick"] = AUTO_TICK.snapshot()
                self.send_json(status_payload)
                return
            if action == "backups":
                self.send_json(backup_index_payload(self.state_path()))
                return
            if action == "settings":
                args = SimpleNamespace(
                    proposal_cooldown_seconds=payload.get("proposal_cooldown_seconds"),
                    strategy_mode=payload.get("strategy_mode"),
                    auto_confirm_orders=payload.get("auto_confirm_orders"),
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_settings, args))
                return
            if action == "preflight":
                args = SimpleNamespace(
                    mode=str(payload.get("mode", "tick")),
                    no_market=bool(payload.get("no_market", False)),
                    state_path=self.state_path(),
                )
                self.send_json(run_paper_command(paper_bot.command_preflight, args))
                return
            if action == "auto/start":
                interval = validate_auto_interval(
                    payload.get("interval_seconds", DEFAULT_AUTO_TICK_INTERVAL_SECONDS)
                )
                mode = validate_auto_mode(payload.get("mode", "tick"))
                preflight_args = SimpleNamespace(
                    mode=mode,
                    no_market=bool(payload.get("no_market_preflight", False)),
                    state_path=self.state_path(),
                )
                preflight_payload = run_paper_command(paper_bot.command_preflight, preflight_args)
                if not preflight_payload.get("can_start_auto"):
                    failed = failed_preflight_messages(preflight_payload)
                    raise paper_bot.PaperBotError("auto preflight failed: " + " | ".join(failed))
                self.send_json({
                    "ok": True,
                    "command": "auto/start",
                    "preflight": preflight_payload,
                    "auto_tick": AUTO_TICK.start(
                        interval,
                        mode=mode,
                        scan_symbol=str(payload.get("symbol", "BTCUSDT")),
                        scan_side=str(payload.get("side", "short")),
                        scan_risk_pct=float(payload.get("risk_pct", paper_bot.STANDARD_RISK_PCT)),
                        scan_leverage=float(payload.get("leverage", paper_bot.MAX_LEVERAGE)),
                        max_consecutive_errors=payload.get("max_consecutive_errors"),
                        auto_confirm=payload.get("auto_confirm"),
                    )
                })
                return
            if action == "auto/stop":
                self.send_json({"ok": True, "command": "auto/stop", "auto_tick": AUTO_TICK.stop()})
                return
            if action == "auto/reset":
                self.send_json({"ok": True, "command": "auto/reset", "auto_tick": AUTO_TICK.reset_halt()})
                return
            if action == "bench/start":
                self.send_json({
                    "ok": True,
                    "command": "bench/start",
                    "bench": BENCH.start(
                        strategies=payload.get("strategies"),
                        interval_seconds=payload.get("interval_seconds"),
                        risk_pct=payload.get("risk_pct"),
                        leverage=payload.get("leverage"),
                    ),
                })
                return
            if action == "bench/stop":
                self.send_json({"ok": True, "command": "bench/stop", "bench": BENCH.stop()})
                return
            if action == "tutor/config":
                try:
                    self.send_json(paper_bot.save_tutor_config(payload.get("config") or payload))
                except paper_bot.PaperBotError as exc:
                    self.send_json({"ok": False, "error": str(exc)}, status=400)
                return
            if action == "tutor/chat":
                try:
                    result = paper_bot.tutor_chat(
                        payload.get("message", ""),
                        mode=payload.get("mode", "chat"),
                        reset=bool(payload.get("reset", False)),
                        state_path=self.state_path(),
                    )
                    result["command"] = "tutor/chat"
                    self.send_json(result)
                except paper_bot.PaperBotError as exc:
                    self.send_json({"ok": False, "error": str(exc)}, status=400)
                return
            if action == "tutor/clear":
                self.send_json(paper_bot.clear_session())
                return
            if action == "reviews":
                args = SimpleNamespace(state_path=self.state_path())

                def _reviews(args):
                    path = paper_bot.state_path_from_args(args)
                    state = paper_bot.load_state(path)
                    return {
                        "ok": True,
                        "command": "reviews",
                        "reviews": paper_bot.trade_reviews(state),
                        "strategy_breakdown": paper_bot.strategy_breakdown(state),
                    }

                self.send_json(run_paper_command(_reviews, args))
                return
            if action == "auto/status":
                self.send_json({"ok": True, "command": "auto/status", "auto_tick": AUTO_TICK.snapshot()})
                return
            self.send_json({"ok": False, "error": "unknown API action"}, status=404)
        except paper_bot.PaperBotError as exc:
            self.send_json({"ok": False, "error": str(exc)}, status=400)


def main():
    parser = argparse.ArgumentParser(description="Run local BTC paper bot web UI.")
    parser.add_argument("--host", default=DEFAULT_HOST)
    parser.add_argument("--port", type=int, default=DEFAULT_PORT)
    parser.add_argument("--behind-nginx", action="store_true", help="Require authentication and HTTPS cookies behind local nginx.")
    parser.add_argument("--state-path", help="Use an isolated paper ledger path for this server.")
    args = parser.parse_args()

    if not WEB_DIR.exists():
        raise SystemExit(f"web directory not found: {WEB_DIR}")

    auth = paper_auth.load_auth(args.host, args.behind_nginx)
    server = ThreadingHTTPServer((args.host, args.port), PaperRequestHandler)
    server.auth = auth
    print("已启用登录保护" if auth else "警告：未设置认证环境变量，仅限 127.0.0.1 本地开发免登录", flush=True)
    server.paper_state_path = str(Path(args.state_path).expanduser().resolve()) if args.state_path else None
    AUTO_TICK.set_state_path(server.paper_state_path)
    print(f"Paper bot UI: http://{args.host}:{args.port}", flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping paper bot UI.", flush=True)
    finally:
        AUTO_TICK.stop()
        server.server_close()


if __name__ == "__main__":
    main()
