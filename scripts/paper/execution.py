"""撮合与持仓执行：成交、止盈止损、权益快照。"""

import math
import uuid
from .constants import CONTRACT_SIZE_BTC, TAKER_FEE_RATE
from .control import active_position, cancel_open_entries_for_plan
from .utils import notional_from_contracts, utc_now


def realized_pnl(side, entry_price, exit_price, contracts):
    quantity_btc = contracts * CONTRACT_SIZE_BTC
    if side == "short":
        return (entry_price - exit_price) * quantity_btc
    return (exit_price - entry_price) * quantity_btc

def close_position(state, position, contracts, exit_price, reason):
    contracts = min(int(contracts), int(position["remaining_contracts"]))
    if contracts <= 0:
        return None
    pnl = realized_pnl(position["side"], position["entry_price"], exit_price, contracts)
    exit_notional = notional_from_contracts(contracts, exit_price)
    fee = exit_notional * TAKER_FEE_RATE
    net_pnl = pnl - fee
    state["cash_balance"] = round(float(state["cash_balance"]) + net_pnl, 8)
    position["remaining_contracts"] = int(position["remaining_contracts"]) - contracts
    position["fees_paid"] = round(float(position.get("fees_paid", 0)) + fee, 8)
    position["realized_pnl"] = round(float(position.get("realized_pnl", 0)) + net_pnl, 8)

    trade = {
        "trade_id": f"tr_{uuid.uuid4().hex[:12]}",
        "position_id": position["position_id"],
        "symbol": position["symbol"],
        "side": position["side"],
        "contracts": contracts,
        "entry_price": position["entry_price"],
        "exit_price": exit_price,
        "gross_pnl": round(pnl, 8),
        "fee": round(fee, 8),
        "realized_pnl": round(net_pnl, 8),
        "reason": reason,
        "closed_at": utc_now(),
        # 复盘上下文（快照自持仓/计划）：策略、形态、入场理由、条件明细、计划价
        "strategy_mode": position.get("strategy_mode"),
        "setup_type": position.get("setup_type"),
        "plan_reason": position.get("plan_reason"),
        "setup_checklist": position.get("setup_checklist"),
        "plan_stop_loss": position.get("stop_loss"),
        "plan_take_profits": position.get("take_profits"),
        "opened_at": position.get("opened_at"),
    }
    state.setdefault("closed_trades", []).append(trade)
    return trade

def fill_entry_order(state, order, candle):
    order_candle_time = order.get("created_candle_time")
    if order_candle_time is not None and int(candle["time"]) <= int(order_candle_time):
        return None

    filled = False
    if order["side"] == "short" and float(candle["high"]) >= float(order["price"]):
        filled = True
    if order["side"] == "long" and float(candle["low"]) <= float(order["price"]):
        filled = True
    if not filled:
        return None

    order["status"] = "filled"
    order["filled_at"] = utc_now()
    order["filled_price"] = order["price"]

    position = active_position(state)
    contracts = int(order["contracts"])
    entry_price = float(order["price"])
    if position:
        old_contracts = int(position["remaining_contracts"])
        new_contracts = old_contracts + contracts
        position["entry_price"] = round(
            (position["entry_price"] * old_contracts + entry_price * contracts) / new_contracts,
            1
        )
        position["remaining_contracts"] = new_contracts
        position["original_contracts"] = int(position["original_contracts"]) + contracts
    else:
        position = {
            "position_id": f"pos_{uuid.uuid4().hex[:12]}",
            "plan_id": order["plan_id"],
            "opened_at": utc_now(),
            "symbol": order["symbol"],
            "instrument": order["instrument"],
            "side": order["side"],
            "entry_price": entry_price,
            "original_contracts": contracts,
            "remaining_contracts": contracts,
            "stop_loss": order["stop_loss"],
            "take_profits": order["take_profits"],
            "leverage": order["leverage"],
            "fees_paid": 0.0,
            "realized_pnl": 0.0,
            # 复盘上下文快照（来自计划），平仓复盘时使用；计划被清理也不丢
            "strategy_mode": order.get("strategy_mode"),
            "setup_type": order.get("setup_type"),
            "plan_reason": order.get("plan_reason"),
            "setup_checklist": order.get("setup_checklist"),
        }
        state.setdefault("positions", []).append(position)
    return order

def process_exits(state, candle):
    position = active_position(state)
    if not position:
        return []

    events = []
    high = float(candle["high"])
    low = float(candle["low"])
    side = position["side"]
    stop_loss = float(position["stop_loss"])

    stop_hit = high >= stop_loss if side == "short" else low <= stop_loss
    if stop_hit:
        plan_id = position.get("plan_id")
        trade = close_position(
            state,
            position,
            int(position["remaining_contracts"]),
            stop_loss,
            "stop_loss"
        )
        if trade:
            events.append(trade)
        cancelled_orders = cancel_open_entries_for_plan(state, plan_id, "position_stopped")
        if cancelled_orders:
            events.append({
                "event_type": "cancel_remaining_entries",
                "reason": "position_stopped",
                "plan_id": plan_id,
                "order_ids": cancelled_orders,
                "created_at": utc_now()
            })
        return events

    for tp in position.get("take_profits", []):
        if tp.get("status") != "open" or int(position["remaining_contracts"]) <= 0:
            continue
        tp_price = float(tp["price"])
        hit = low <= tp_price if side == "short" else high >= tp_price
        if not hit:
            continue

        if float(tp.get("close_pct", 1.0)) >= 1.0:
            contracts = int(position["remaining_contracts"])
        else:
            contracts = max(1, math.floor(int(position["remaining_contracts"]) * float(tp["close_pct"])))
        trade = close_position(state, position, contracts, tp_price, "take_profit")
        tp["status"] = "filled"
        tp["filled_at"] = utc_now()
        if trade:
            events.append(trade)

    if events and not active_position(state):
        plan_id = position.get("plan_id")
        cancelled_orders = cancel_open_entries_for_plan(state, plan_id, "position_closed")
        if cancelled_orders:
            events.append({
                "event_type": "cancel_remaining_entries",
                "reason": "position_closed",
                "plan_id": plan_id,
                "order_ids": cancelled_orders,
                "created_at": utc_now()
            })

    return events

def update_equity_snapshot(state, mark_price):
    unrealized = 0.0
    for position in state.get("positions", []):
        contracts = int(position.get("remaining_contracts", 0))
        if contracts <= 0:
            continue
        unrealized += realized_pnl(position["side"], position["entry_price"], mark_price, contracts)
    equity = float(state["cash_balance"]) + unrealized
    state["equity"] = round(equity, 8)
    state["peak_equity"] = round(max(float(state.get("peak_equity", equity)), equity), 8)
    if state["peak_equity"] > 0:
        drawdown_pct = (state["peak_equity"] - equity) / state["peak_equity"] * 100
        state["max_drawdown_pct"] = round(max(float(state.get("max_drawdown_pct", 0)), drawdown_pct), 4)
    return round(unrealized, 8)

def record_equity_snapshot(state, mark_price, unrealized, source):
    snapshot = {
        "created_at": utc_now(),
        "source": source,
        "equity": state.get("equity"),
        "cash_balance": state.get("cash_balance"),
        "unrealized_pnl": round(float(unrealized), 8),
        "mark_price": round(float(mark_price), 4),
        "open_position_contracts": sum(
            int(position.get("remaining_contracts", 0))
            for position in state.get("positions", [])
            if int(position.get("remaining_contracts", 0)) > 0
        )
    }
    snapshots = state.setdefault("equity_snapshots", [])
    snapshots.append(snapshot)
    if len(snapshots) > 500:
        del snapshots[:-500]
    return snapshot
