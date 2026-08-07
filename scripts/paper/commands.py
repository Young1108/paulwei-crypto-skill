"""CLI 子命令实现。"""

from types import SimpleNamespace
from .constants import BACKUP_RETENTION_COUNT, DEFAULT_BALANCE, DEFAULT_STRATEGY_MODE, MAX_LEVERAGE, MAX_PROPOSE_COOLDOWN_SECONDS, MIN_PROPOSE_COOLDOWN_SECONDS, PROPOSE_COOLDOWN_SECONDS, PaperBotError, STANDARD_RISK_PCT, STRATEGY_MODES, SUPPORTED_SYMBOL
from .control import active_entry_orders, active_pending_plans, active_position, append_daily_loss_lock_event, cancel_items, effective_proposal_cooldown_seconds, expire_stale_items, is_risk_locked, pause_trading, proposal_cooldown_remaining, record_proposal_attempt, resume_trading
from .execution import fill_entry_order, process_exits, record_equity_snapshot, update_equity_snapshot
from .market import latest_mexc_candle, latest_mexc_ticker, run_analyze
from .plan import build_short_plan, upsert_pending_plan
from .reporting import status_payload
from .state import backup_metadata, backup_state_file, initial_state, load_state, save_state, state_path_from_args, state_settings
from .utils import current_candle_time_ms, epoch_ms, normalize_symbol, utc_now, validate_proposal_cooldown_seconds, validate_strategy_mode


def command_init(args):
    balance = float(args.balance)
    if balance <= 0:
        raise PaperBotError("balance must be positive.")
    path = state_path_from_args(args)
    backup_path = backup_state_file(path)
    state = initial_state(balance)
    save_state(path, state)
    return {
        "ok": True,
        "command": "init",
        "state_path": str(path),
        "backup_path": str(backup_path) if backup_path else None,
        "state": state
    }

def command_backups(args):
    path = state_path_from_args(args)
    backup_dir = path.parent / "backups"
    return {
        "ok": True,
        "command": "backups",
        "state_path": str(path),
        "backup_dir": str(backup_dir),
        "retention_count": BACKUP_RETENTION_COUNT,
        "backups": backup_metadata(path),
    }

def command_settings(args):
    path = state_path_from_args(args)
    state = load_state(path)
    updated = False
    settings = state_settings(state)
    raw_cooldown = getattr(args, "proposal_cooldown_seconds", None)
    if raw_cooldown is not None:
        settings["proposal_cooldown_seconds"] = validate_proposal_cooldown_seconds(raw_cooldown)
        updated = True
    raw_mode = getattr(args, "strategy_mode", None)
    if raw_mode is not None:
        settings["strategy_mode"] = validate_strategy_mode(raw_mode)
        updated = True
    raw_confirm = getattr(args, "auto_confirm_orders", None)
    if raw_confirm is not None:
        if isinstance(raw_confirm, str):
            settings["auto_confirm_orders"] = raw_confirm.strip().lower() in {"1", "true", "yes", "on"}
        else:
            settings["auto_confirm_orders"] = bool(raw_confirm)
        updated = True
    if updated:
        state["settings"] = settings
        save_state(path, state)
    return {
        "ok": True,
        "command": "settings",
        "state_path": str(path),
        "updated": updated,
        "settings": state_settings(state),
        "limits": {
            "proposal_cooldown_seconds": {
                "min": MIN_PROPOSE_COOLDOWN_SECONDS,
                "max": MAX_PROPOSE_COOLDOWN_SECONDS,
                "default": PROPOSE_COOLDOWN_SECONDS,
            },
            "strategy_mode": {
                "choices": sorted(STRATEGY_MODES),
                "default": DEFAULT_STRATEGY_MODE,
            },
        }
    }

def command_propose(args):
    symbol = normalize_symbol(args.symbol)
    if args.side != "short":
        raise PaperBotError("Paper v1 only supports --side short.")
    path = state_path_from_args(args)
    state = load_state(path)
    expired_items = expire_stale_items(state)

    if state.get("trading_paused"):
        if expired_items:
            save_state(path, state)
        return {
            "ok": True,
            "status": "paused",
            "reason": "新草案已手动暂停；tick 仍可继续管理已有模拟挂单和持仓。",
            "pause_reason": state.get("pause_reason"),
            "paused_at": state.get("paused_at"),
            "expired_items": expired_items
        }

    locked, daily_pnl, lock_amount = is_risk_locked(state)
    if locked:
        append_daily_loss_lock_event(state, daily_pnl, lock_amount)
        save_state(path, state)
        return {
            "ok": True,
            "status": "risk_locked",
            "reason": "日内累计亏损达到 2%，停止生成新计划。",
            "daily_realized_pnl": daily_pnl,
            "lock_amount": lock_amount
        }

    if active_position(state) or active_entry_orders(state) or active_pending_plans(state):
        if expired_items:
            save_state(path, state)
        return {
            "ok": True,
            "status": "wait",
            "reason": "已有持仓、开放入场挂单或待确认草案，v1 不叠加新方向。",
            "expired_items": expired_items
        }

    force = bool(getattr(args, "force", False))
    cooldown_remaining = 0 if force else proposal_cooldown_remaining(state)
    if cooldown_remaining > 0:
        if expired_items:
            save_state(path, state)
        last_status = state.get("last_proposal_status")
        last_reason = state.get("last_proposal_reason")
        cool_secs = effective_proposal_cooldown_seconds(state)
        if last_status == "wait" and last_reason:
            reason = (
                f"草案生成冷却中（观望后防连点，仅 {cool_secs} 秒，不是扫描本身很慢）。"
                f"上次未生成可挂单计划：{last_reason}"
            )
        elif last_status == "placeable":
            reason = (
                "草案生成冷却中（成功出计划后的冷却）。"
                "若已有待确认草案，请先确认挂单或取消；否则稍后再试。"
            )
        else:
            reason = "草案生成处于冷却期，避免重复请求行情分析。"
        return {
            "ok": True,
            "status": "cooldown",
            "reason": reason,
            "cooldown_seconds": cool_secs,
            "cooldown_remaining_seconds": cooldown_remaining,
            "last_proposal_at": state.get("last_proposal_at"),
            "last_proposal_status": last_status,
            "last_proposal_reason": last_reason,
            "expired_items": expired_items
        }

    analysis = run_analyze(symbol)
    result = build_short_plan(state, analysis, args.risk_pct, args.leverage)
    record_proposal_attempt(state, result)
    if result.get("status") == "placeable":
        upsert_pending_plan(state, result["plan"])
    save_state(path, state)
    return result

def command_place(args):
    path = state_path_from_args(args)
    state = load_state(path)
    expire_stale_items(state)
    plan = next(
        (item for item in state.get("pending_plans", []) if item.get("plan_id") == args.plan_id),
        None
    )
    if not plan:
        raise PaperBotError(f"plan_id not found: {args.plan_id}")
    if plan.get("status") != "pending":
        save_state(path, state)
        raise PaperBotError(f"plan is not pending: {args.plan_id}")
    if active_position(state) or active_entry_orders(state):
        raise PaperBotError("existing position or open entry orders detected.")

    open_orders = []
    created_at = utc_now()
    created_at_ms = epoch_ms()
    created_candle_time = current_candle_time_ms(created_at_ms)
    for entry in plan["entries"]:
        order = {
            "order_id": entry["order_id"],
            "plan_id": plan["plan_id"],
            "created_at": created_at,
            "created_at_ms": created_at_ms,
            "created_candle_time": created_candle_time,
            "expires_at": plan["expires_at"],
            "symbol": plan["symbol"],
            "instrument": plan["instrument"],
            "side": plan["side"],
            "order_type": "limit",
            "price": entry["price"],
            "contracts": entry["contracts"],
            "status": "open",
            "reduce_only": False,
            "stop_loss": plan["stop_loss"],
            "take_profits": plan["take_profits"],
            "leverage": plan["leverage"],
            "fee_rate": entry["fee_rate"],
            # 复盘上下文快照：平仓后即使计划被清理，也能回溯这笔交易的策略逻辑
            "strategy_mode": plan.get("strategy_mode"),
            "setup_type": plan.get("setup_type"),
            "plan_reason": plan.get("reason"),
            "setup_checklist": plan.get("setup_checklist"),
        }
        open_orders.append(order)

    state.setdefault("open_orders", []).extend(open_orders)
    for item in state.get("pending_plans", []):
        if item.get("plan_id") == plan["plan_id"]:
            item["status"] = "placed"
            item["placed_at"] = created_at
    state["last_action"] = "placed"
    save_state(path, state)
    return {
        "ok": True,
        "command": "place",
        "plan_id": plan["plan_id"],
        "open_orders": open_orders
    }

def command_pause(args):
    path = state_path_from_args(args)
    state = load_state(path)
    if state.get("trading_paused"):
        return {
            "ok": True,
            "command": "pause",
            "status": "already_paused",
            "trading_paused": True,
            "pause_reason": state.get("pause_reason"),
            "paused_at": state.get("paused_at"),
        }
    event = pause_trading(state, getattr(args, "reason", None))
    save_state(path, state)
    return {
        "ok": True,
        "command": "pause",
        "status": "paused",
        "trading_paused": True,
        "event": event,
    }

def command_resume(args):
    path = state_path_from_args(args)
    state = load_state(path)
    if not state.get("trading_paused"):
        return {
            "ok": True,
            "command": "resume",
            "status": "already_running",
            "trading_paused": False,
            "resumed_at": state.get("resumed_at"),
        }
    event = resume_trading(state, getattr(args, "reason", None))
    save_state(path, state)
    return {
        "ok": True,
        "command": "resume",
        "status": "resumed",
        "trading_paused": False,
        "event": event,
    }

def command_cancel(args):
    path = state_path_from_args(args)
    state = load_state(path)
    expired_items = expire_stale_items(state)
    result = cancel_items(
        state,
        plan_id=getattr(args, "plan_id", None),
        order_id=getattr(args, "order_id", None),
        cancel_all=bool(getattr(args, "all", False)),
    )
    save_state(path, state)
    return {
        "ok": True,
        "command": "cancel",
        "expired_items": expired_items,
        **result
    }

def command_tick(args):
    path = state_path_from_args(args)
    state = load_state(path)
    expired_items = expire_stale_items(state)
    candle = latest_mexc_candle()
    ticker = latest_mexc_ticker()
    mark_price = float(ticker.get("fair_price") or ticker["price"])
    candle_time = int(candle["time"])
    last_processed = state.get("last_processed_candle_time")

    filled_orders = []
    exit_events = []
    tick_status = "processed"
    if last_processed is not None and candle_time <= int(last_processed):
        tick_status = "already_processed"
    else:
        for order in state.get("open_orders", []):
            if order.get("status") != "open" or order.get("reduce_only", False):
                continue
            filled = fill_entry_order(state, order, candle)
            if filled:
                filled_orders.append(filled)
        exit_events = process_exits(state, candle)
        state["last_processed_candle_time"] = candle_time

    unrealized = update_equity_snapshot(state, mark_price)
    last_market_timestamp = state.get("last_market_timestamp")
    should_record_market_snapshot = tick_status == "processed" or ticker.get("timestamp") != last_market_timestamp
    equity_snapshot = None
    if should_record_market_snapshot:
        state.setdefault("funding_snapshots", []).append({
            "created_at": utc_now(),
            "symbol": SUPPORTED_SYMBOL,
            "funding_rate": ticker.get("funding_rate", 0),
            "mark_price": mark_price
        })
        equity_snapshot = record_equity_snapshot(state, mark_price, unrealized, tick_status)
    locked, daily_pnl, lock_amount = is_risk_locked(state)
    if locked:
        append_daily_loss_lock_event(state, daily_pnl, lock_amount)

    state["last_tick_at"] = utc_now()
    state["last_candle_time"] = candle_time
    state["last_market_timestamp"] = ticker.get("timestamp")
    state["last_action"] = tick_status
    save_state(path, state)
    return {
        "ok": True,
        "command": "tick",
        "status": tick_status,
        "candle": candle,
        "ticker": ticker,
        "expired_items": expired_items,
        "filled_orders": filled_orders,
        "exit_events": exit_events,
        "unrealized_pnl": unrealized,
        "equity_snapshot": equity_snapshot,
        "equity": state["equity"],
        "risk_locked": locked
    }

def command_scan(args):
    tick_payload = command_tick(args)
    propose_args = SimpleNamespace(
        symbol=getattr(args, "symbol", SUPPORTED_SYMBOL),
        side=getattr(args, "side", "short"),
        risk_pct=getattr(args, "risk_pct", STANDARD_RISK_PCT),
        leverage=getattr(args, "leverage", MAX_LEVERAGE),
        force=getattr(args, "force", False),
        state_path=getattr(args, "state_path", None),
    )
    proposal_payload = command_propose(propose_args)
    return {
        "ok": True,
        "command": "scan",
        "tick": tick_payload,
        "proposal": proposal_payload,
    }

def command_status(args):
    path = state_path_from_args(args)
    state = load_state(path)
    expired_items = expire_stale_items(state)
    market = None
    market_error = None
    if not args.no_market:
        try:
            market = latest_mexc_ticker()
        except PaperBotError as exc:
            market_error = str(exc)
            market = None
    if market is not None:
        state["last_market_timestamp"] = market.get("timestamp")
    payload = status_payload(state, market, market_error, expired_items)
    if expired_items or market is not None:
        save_state(path, state)
    return payload


def command_backtest(args):
    """历史回测：拉取历史 K 线并对全部（或指定）策略回测，返回统计排行。

    不依赖账本文件；等价于 Web 端 GET /api/backtest。
    """
    interval = getattr(args, "interval", "Min60")
    days = getattr(args, "days", 30)
    raw_modes = getattr(args, "modes", None)
    modes = [m.strip() for m in raw_modes.split(",") if m.strip()] if raw_modes else None
    balance = float(getattr(args, "balance", DEFAULT_BALANCE))
    risk_pct = float(getattr(args, "risk_pct", STANDARD_RISK_PCT))
    leverage = float(getattr(args, "leverage", MAX_LEVERAGE))

    # 延迟导入避免循环依赖（backtest 依赖 plan/execution，commands 位于其上层）
    from .backtest import backtest_all, fetch_history_klines

    klines = fetch_history_klines(interval, days)
    results = backtest_all(
        klines,
        modes=modes,
        balance=balance,
        risk_pct=risk_pct,
        leverage=leverage,
    )
    # CLI 输出精简：去掉大体积权益曲线，保留统计
    for result in results:
        result.pop("equity_curve", None)
    return {
        "ok": True,
        "command": "backtest",
        "interval": interval,
        "days": days,
        "results": results,
    }
