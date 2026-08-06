"""绩效与状态报表：绩效统计、风控摘要、交易复盘、策略归因。"""

from .constants import DAILY_LOSS_LOCK_PCT, DEFAULT_BALANCE, MAX_LEVERAGE, MAX_RISK_PCT, STANDARD_RISK_PCT
from .control import active_position, daily_realized_pnl, is_risk_locked, proposal_control_summary
from .execution import update_equity_snapshot
from .market import market_age_seconds, market_status
from .state import state_settings
from .utils import parse_utc_ms


def trade_reviews(state):
    """已平仓交易的复盘视图：策略上下文、入场理由、计划价、持仓时长，最新在前。"""
    reviews = []
    for trade in state.get("closed_trades", []):
        held_seconds = None
        opened = trade.get("opened_at")
        closed = trade.get("closed_at")
        if opened and closed:
            try:
                held_seconds = max(0, (parse_utc_ms(closed) - parse_utc_ms(opened)) // 1000)
            except (TypeError, ValueError):
                held_seconds = None
        reviews.append({
            "trade_id": trade.get("trade_id"),
            "closed_at": trade.get("closed_at"),
            "opened_at": trade.get("opened_at"),
            "held_seconds": held_seconds,
            "strategy_mode": trade.get("strategy_mode") or "--",
            "setup_type": trade.get("setup_type") or "--",
            "entry_reason": trade.get("plan_reason") or "--",
            "entry_price": trade.get("entry_price"),
            "exit_price": trade.get("exit_price"),
            "plan_stop_loss": trade.get("plan_stop_loss"),
            "plan_take_profits": trade.get("plan_take_profits"),
            "contracts": trade.get("contracts"),
            "realized_pnl": trade.get("realized_pnl"),
            "exit_reason": trade.get("reason"),
            "checklist": trade.get("setup_checklist"),
        })
    return list(reversed(reviews))


def strategy_breakdown(state):
    """按策略模式归因：交易数、胜率、净盈亏、平均盈亏。"""
    groups = {}
    for trade in state.get("closed_trades", []):
        mode = trade.get("strategy_mode") or "unknown"
        group = groups.setdefault(mode, {"trades": [], "wins": 0, "pnl": 0.0})
        group["trades"].append(trade)
        pnl = float(trade.get("realized_pnl", 0))
        group["pnl"] = round(group["pnl"] + pnl, 4)
        if pnl > 0:
            group["wins"] += 1
    breakdown = []
    for mode, group in sorted(groups.items()):
        count = len(group["trades"])
        breakdown.append({
            "strategy_mode": mode,
            "trade_count": count,
            "win_rate_pct": round(group["wins"] / count * 100, 2) if count else 0.0,
            "net_pnl_usdt": group["pnl"],
            "avg_pnl_usdt": round(group["pnl"] / count, 4) if count else 0.0,
        })
    return breakdown


def performance_summary(state, unrealized=0.0):
    trades = state.get("closed_trades", [])
    realized_values = [float(trade.get("realized_pnl", 0)) for trade in trades]
    total_realized = round(sum(realized_values), 8)
    gross_profit = round(sum(value for value in realized_values if value > 0), 8)
    gross_loss = round(abs(sum(value for value in realized_values if value < 0)), 8)
    wins = sum(1 for value in realized_values if value > 0)
    losses = sum(1 for value in realized_values if value < 0)
    trade_count = len(trades)
    win_rate_pct = round(wins / trade_count * 100, 2) if trade_count else 0.0
    profit_factor = round(gross_profit / gross_loss, 4) if gross_loss > 0 else None
    equity = float(state.get("equity", state.get("cash_balance", 0)))
    peak_equity = float(state.get("peak_equity", equity))
    current_drawdown_pct = round((peak_equity - equity) / peak_equity * 100, 4) if peak_equity > 0 else 0.0
    return {
        "trade_count": trade_count,
        "wins": wins,
        "losses": losses,
        "win_rate_pct": win_rate_pct,
        "gross_profit_usdt": gross_profit,
        "gross_loss_usdt": gross_loss,
        "profit_factor": profit_factor,
        "realized_pnl_usdt": total_realized,
        "unrealized_pnl_usdt": round(float(unrealized), 8),
        "net_pnl_usdt": round(total_realized + float(unrealized), 8),
        "current_drawdown_pct": current_drawdown_pct,
        "max_drawdown_pct": state.get("max_drawdown_pct", 0),
        "equity_snapshots_count": len(state.get("equity_snapshots", [])),
    }

def risk_summary(state):
    initial_balance = float(state.get("initial_balance", DEFAULT_BALANCE))
    equity = float(state.get("equity", state.get("cash_balance", initial_balance)))
    daily_pnl = daily_realized_pnl(state)
    daily_loss_limit = round(initial_balance * DAILY_LOSS_LOCK_PCT, 8)
    daily_loss_used = round(max(0.0, -daily_pnl), 8)
    daily_loss_remaining = round(max(0.0, daily_loss_limit - daily_loss_used), 8)
    locked, _, lock_amount = is_risk_locked(state)
    return {
        "initial_balance_usdt": round(initial_balance, 8),
        "equity_usdt": round(equity, 8),
        "standard_risk_pct": STANDARD_RISK_PCT,
        "standard_risk_usdt": round(equity * STANDARD_RISK_PCT, 8),
        "max_risk_pct": MAX_RISK_PCT,
        "max_risk_usdt": round(equity * MAX_RISK_PCT, 8),
        "max_leverage": MAX_LEVERAGE,
        "daily_realized_pnl_usdt": daily_pnl,
        "daily_loss_limit_usdt": daily_loss_limit,
        "daily_loss_used_usdt": daily_loss_used,
        "daily_loss_remaining_usdt": daily_loss_remaining,
        "daily_lock_amount_usdt": lock_amount,
        "risk_locked": locked,
        "trading_paused": bool(state.get("trading_paused")),
        "pause_reason": state.get("pause_reason"),
        "paused_at": state.get("paused_at"),
    }

def decorate_orders_with_market(orders, mark_price):
    decorated = []
    for order in orders:
        item = dict(order)
        if mark_price:
            item["distance_to_market_pct"] = round((float(order["price"]) - mark_price) / mark_price * 100, 4)
        decorated.append(item)
    return decorated

def status_payload(state, market=None, market_error=None, expired_items=None):
    active_pos = active_position(state)
    unrealized = 0.0
    mark_price = market.get("fair_price") if market else None
    if mark_price is not None:
        unrealized = update_equity_snapshot(state, mark_price)
    open_orders = [
        order for order in state.get("open_orders", [])
        if order.get("status") == "open"
    ]
    return {
        "ok": True,
        "command": "status",
        "mode": state.get("mode"),
        "exchange": state.get("exchange"),
        "market": market,
        "market_status": market_status(market),
        "market_age_seconds": market_age_seconds(market),
        "market_error": market_error,
        "cash_balance": state.get("cash_balance"),
        "equity": state.get("equity"),
        "unrealized_pnl": unrealized,
        "daily_realized_pnl": daily_realized_pnl(state),
        "max_drawdown_pct": state.get("max_drawdown_pct", 0),
        "performance": performance_summary(state, unrealized),
        "risk_summary": risk_summary(state),
        "proposal_control": proposal_control_summary(state),
        "settings": state_settings(state),
        "strategy_mode": state_settings(state)["strategy_mode"],
        "last_setup_checklist": state.get("last_setup_checklist"),
        "risk_locked": is_risk_locked(state)[0],
        "trading_paused": bool(state.get("trading_paused")),
        "pause_reason": state.get("pause_reason"),
        "paused_at": state.get("paused_at"),
        "resumed_at": state.get("resumed_at"),
        "position": active_pos,
        "open_orders": decorate_orders_with_market(open_orders, mark_price),
        "pending_plans": [
            plan for plan in state.get("pending_plans", [])
            if plan.get("status") == "pending"
        ],
        "closed_trades_count": len(state.get("closed_trades", [])),
        "closed_trades": state.get("closed_trades", [])[-20:],
        "equity_snapshots": state.get("equity_snapshots", [])[-100:],
        "risk_events": state.get("risk_events", [])[-5:],
        "expired_items": expired_items or [],
        "last_tick_at": state.get("last_tick_at"),
        "last_candle_time": state.get("last_candle_time"),
        "last_processed_candle_time": state.get("last_processed_candle_time"),
        "last_market_timestamp": state.get("last_market_timestamp"),
        "last_action": state.get("last_action")
    }
