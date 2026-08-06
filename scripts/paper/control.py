"""风控与交易控制：冷却/暂停/恢复/取消/订单查询/日损锁定。"""

import math
import uuid
from .constants import DAILY_LOSS_LOCK_PCT, DEFAULT_STRATEGY_MODE, PLAN_EXPIRY_SECONDS, PRACTICE_LIKE_MODES, PRACTICE_WAIT_PROPOSE_COOLDOWN_SECONDS, PaperBotError, WAIT_PROPOSE_COOLDOWN_SECONDS
from .state import state_settings
from .utils import epoch_ms, parse_utc_ms, today_utc, utc_now


def append_control_event(state, event_type, reason):
    event = {
        "event_type": event_type,
        "reason": reason,
        "created_at": utc_now(),
    }
    state.setdefault("risk_events", []).append(event)
    return event

def pause_trading(state, reason):
    now = utc_now()
    normalized_reason = str(reason or "manual_pause").strip() or "manual_pause"
    state["trading_paused"] = True
    state["pause_reason"] = normalized_reason
    state["paused_at"] = now
    state["last_action"] = "paused"
    return append_control_event(state, "manual_pause", normalized_reason)

def resume_trading(state, reason):
    now = utc_now()
    normalized_reason = str(reason or "manual_resume").strip() or "manual_resume"
    state["trading_paused"] = False
    state["pause_reason"] = None
    state["resumed_at"] = now
    state["last_action"] = "resumed"
    return append_control_event(state, "manual_resume", normalized_reason)

def daily_realized_pnl(state, day=None):
    day = day or today_utc()
    total = 0.0
    for trade in state.get("closed_trades", []):
        if str(trade.get("closed_at", "")).startswith(day):
            total += float(trade.get("realized_pnl", 0))
    return round(total, 8)

def is_risk_locked(state):
    daily_pnl = daily_realized_pnl(state)
    lock_amount = -float(state["initial_balance"]) * DAILY_LOSS_LOCK_PCT
    return daily_pnl <= lock_amount, daily_pnl, lock_amount

def effective_proposal_cooldown_seconds(state):
    """按上次草案结果选择冷却时长：wait 用短冷却，placeable 用账本设置。"""
    status = state.get("last_proposal_status")
    if status == "wait":
        mode = state_settings(state).get("strategy_mode", DEFAULT_STRATEGY_MODE)
        if mode in PRACTICE_LIKE_MODES:
            return PRACTICE_WAIT_PROPOSE_COOLDOWN_SECONDS
        return WAIT_PROPOSE_COOLDOWN_SECONDS
    return state_settings(state)["proposal_cooldown_seconds"]

def proposal_cooldown_remaining(state, now_ms=None):
    last_ms = parse_utc_ms(state.get("last_proposal_at"))
    if last_ms is None:
        return 0
    # 仅对真正跑过分析的结果计冷却；paused/risk_locked 等不走 record_proposal_attempt。
    status = state.get("last_proposal_status")
    if status not in {"wait", "placeable"}:
        return 0
    cooldown_seconds = effective_proposal_cooldown_seconds(state)
    if cooldown_seconds <= 0:
        return 0
    current_ms = now_ms if now_ms is not None else epoch_ms()
    elapsed_seconds = max(0.0, (current_ms - last_ms) / 1000)
    return max(0, int(math.ceil(cooldown_seconds - elapsed_seconds)))

def record_proposal_attempt(state, result):
    reason = result.get("reason")
    if not reason and result.get("plan"):
        reason = result["plan"].get("reason")
    state["last_proposal_at"] = utc_now()
    state["last_proposal_status"] = result.get("status")
    state["last_proposal_reason"] = reason

def proposal_control_summary(state):
    locked, _, _ = is_risk_locked(state)
    has_position = active_position(state) is not None
    has_order = bool(active_entry_orders(state))
    has_plan = bool(active_pending_plans(state))
    cooldown_remaining = proposal_cooldown_remaining(state)
    blockers = []
    if locked:
        blockers.append("risk_locked")
    if state.get("trading_paused"):
        blockers.append("paused")
    if has_position:
        blockers.append("position")
    if has_order:
        blockers.append("open_order")
    if has_plan:
        blockers.append("pending_plan")
    if cooldown_remaining > 0:
        blockers.append("cooldown")
    return {
        "can_propose": not blockers,
        "blockers": blockers,
        "cooldown_seconds": effective_proposal_cooldown_seconds(state),
        "configured_cooldown_seconds": state_settings(state)["proposal_cooldown_seconds"],
        "wait_cooldown_seconds": (
            PRACTICE_WAIT_PROPOSE_COOLDOWN_SECONDS
            if state_settings(state).get("strategy_mode") in PRACTICE_LIKE_MODES
            else WAIT_PROPOSE_COOLDOWN_SECONDS
        ),
        "cooldown_remaining_seconds": cooldown_remaining,
        "last_proposal_at": state.get("last_proposal_at"),
        "last_proposal_status": state.get("last_proposal_status"),
        "last_proposal_reason": state.get("last_proposal_reason"),
    }

def active_entry_orders(state):
    return [
        order for order in state.get("open_orders", [])
        if order.get("status") == "open" and not order.get("reduce_only", False)
    ]

def active_pending_plans(state):
    return [
        plan for plan in state.get("pending_plans", [])
        if plan.get("status") == "pending"
    ]

def active_position(state):
    positions = [
        position for position in state.get("positions", [])
        if int(position.get("remaining_contracts", 0)) > 0
    ]
    return positions[0] if positions else None

def expire_stale_items(state, now_ms=None):
    now_value = now_ms if now_ms is not None else epoch_ms()
    expired = []
    current_time = utc_now()

    for plan in state.get("pending_plans", []):
        if plan.get("status") != "pending":
            continue
        expires_at_ms = parse_utc_ms(plan.get("expires_at"))
        if expires_at_ms and expires_at_ms <= now_value:
            plan["status"] = "expired"
            plan["expired_at"] = current_time
            plan["expire_reason"] = "plan_expired"
            expired.append({"type": "plan", "plan_id": plan.get("plan_id")})

    for order in state.get("open_orders", []):
        if order.get("status") != "open" or order.get("reduce_only", False):
            continue
        expires_at_ms = parse_utc_ms(order.get("expires_at"))
        if not expires_at_ms:
            created_at_ms = order.get("created_at_ms") or parse_utc_ms(order.get("created_at"))
            if created_at_ms:
                expires_at_ms = int(created_at_ms) + PLAN_EXPIRY_SECONDS * 1000
        if expires_at_ms and expires_at_ms <= now_value:
            order["status"] = "expired"
            order["expired_at"] = current_time
            order["expire_reason"] = "order_expired"
            expired.append({"type": "order", "order_id": order.get("order_id"), "plan_id": order.get("plan_id")})

    return expired

def cancel_items(state, plan_id=None, order_id=None, cancel_all=False, reason="manual_cancel"):
    if not cancel_all and not plan_id and not order_id:
        raise PaperBotError("cancel requires --all, --plan-id or --order-id.")

    current_time = utc_now()
    cancelled_plans = []
    cancelled_orders = []

    for plan in state.get("pending_plans", []):
        matches = cancel_all or (plan_id and plan.get("plan_id") == plan_id)
        if matches and plan.get("status") == "pending":
            plan["status"] = "cancelled"
            plan["cancelled_at"] = current_time
            plan["cancel_reason"] = reason
            cancelled_plans.append(plan.get("plan_id"))

    for order in state.get("open_orders", []):
        matches = (
            cancel_all
            or (plan_id and order.get("plan_id") == plan_id)
            or (order_id and order.get("order_id") == order_id)
        )
        if matches and order.get("status") == "open" and not order.get("reduce_only", False):
            order["status"] = "cancelled"
            order["cancelled_at"] = current_time
            order["cancel_reason"] = reason
            cancelled_orders.append(order.get("order_id"))

    if not cancel_all and not cancelled_plans and not cancelled_orders:
        raise PaperBotError("No cancellable pending plan or open entry order matched.")

    state["last_action"] = "cancelled" if (cancelled_plans or cancelled_orders) else "cancel_noop"
    return {
        "cancelled_plans": cancelled_plans,
        "cancelled_orders": cancelled_orders,
        "cancelled_count": len(cancelled_plans) + len(cancelled_orders)
    }

def cancel_open_entries_for_plan(state, plan_id, reason):
    if not plan_id:
        return []
    current_time = utc_now()
    cancelled = []
    for order in state.get("open_orders", []):
        if (
            order.get("plan_id") == plan_id
            and order.get("status") == "open"
            and not order.get("reduce_only", False)
        ):
            order["status"] = "cancelled"
            order["cancelled_at"] = current_time
            order["cancel_reason"] = reason
            cancelled.append(order.get("order_id"))
    return cancelled

def append_daily_loss_lock_event(state, daily_pnl, lock_amount):
    day = today_utc()
    for event in reversed(state.get("risk_events", [])):
        if event.get("type") == "daily_loss_lock" and str(event.get("created_at", "")).startswith(day):
            return None
    event = {
        "event_id": f"risk_{uuid.uuid4().hex[:12]}",
        "type": "daily_loss_lock",
        "created_at": utc_now(),
        "daily_realized_pnl": daily_pnl,
        "lock_amount": lock_amount
    }
    state.setdefault("risk_events", []).append(event)
    return event
