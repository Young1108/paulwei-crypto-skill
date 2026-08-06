"""交易计划构建：入场分档、止损止盈、仓位计算。"""

from datetime import datetime, timezone
import math
import time
import uuid
from .constants import MAKER_FEE_RATE, MAX_RISK_PCT, MEXC_SYMBOL, MIN_VOL, PLAN_EXPIRY_SECONDS, PaperBotError, SUPPORTED_SYMBOL
from .state import state_settings
from .strategies import choose_short_setup
from .utils import contracts_from_notional, notional_from_contracts, round_price, short_psych_price, utc_now, validate_leverage


def split_contracts(total_contracts):
    first = math.floor(total_contracts * 0.5)
    second = math.floor(total_contracts * 0.3)
    third = total_contracts - first - second
    parts = [first, second, third]
    return [int(part) for part in parts if part > 0]

def build_short_plan(state, analysis, risk_pct, leverage):
    validate_leverage(leverage)
    if risk_pct <= 0 or risk_pct > MAX_RISK_PCT:
        raise PaperBotError(f"risk_pct must be > 0 and <= {MAX_RISK_PCT}.")

    strategy_mode = state_settings(state)["strategy_mode"]
    setup = choose_short_setup(analysis, mode=strategy_mode)
    if setup.get("setup_checklist"):
        state["last_setup_checklist"] = setup["setup_checklist"]
    if setup["status"] != "placeable":
        return {
            "ok": True,
            "status": setup["status"],
            "reason": setup["reason"],
            "strategy_mode": strategy_mode,
            "setup_checklist": setup.get("setup_checklist"),
            "blockers": setup.get("blockers", []),
            "analysis": {
                "price": analysis["price"]["current"],
                "provider": analysis["data_source"]["provider"],
                "timestamp": analysis["timestamp"]
            }
        }

    entry_low, entry_high = setup["entry_zone"]
    raw_entries = [
        short_psych_price(entry_low, 111),
        short_psych_price((entry_low + entry_high) / 2, 222),
        short_psych_price(entry_high, 333),
    ]
    entry_prices = sorted(set(raw_entries))
    while len(entry_prices) < 3:
        entry_prices.append(round_price(entry_prices[-1] + 111, "up"))
    entry_prices = entry_prices[:3]

    stop_loss = max(setup["invalid_above"], round_price(max(entry_prices) * 1.008, "up"))
    weighted_entry = sum(price * weight for price, weight in zip(entry_prices, [0.5, 0.3, 0.2]))
    stop_distance_pct = (stop_loss - weighted_entry) / weighted_entry
    if stop_distance_pct <= 0:
        raise PaperBotError("invalid stop distance for short plan.")

    equity = float(state["equity"])
    # 共振强度联动仓位（仅 combo 会带 >1 的倍数）：仍受 MAX_RISK_PCT 硬上限约束。
    risk_multiplier = float(setup.get("risk_multiplier", 1.0))
    effective_risk_pct = round(min(risk_pct * risk_multiplier, MAX_RISK_PCT), 6)
    risk_amount = round(equity * effective_risk_pct, 4)
    raw_notional = risk_amount / stop_distance_pct
    max_notional = equity * leverage
    notional = min(raw_notional, max_notional)
    total_contracts = contracts_from_notional(notional, weighted_entry)
    if total_contracts < MIN_VOL:
        raise PaperBotError("calculated contracts below MEXC minVol.")

    notional = notional_from_contracts(total_contracts, weighted_entry)
    required_margin = notional / leverage
    if required_margin > float(state["cash_balance"]):
        raise PaperBotError("required margin exceeds paper cash balance.")
    max_loss = round(notional * stop_distance_pct, 4)

    supports = [float(value) for value in analysis["levels"].get("support", [])]
    price = float(analysis["price"]["current"])
    tp1 = next((support for support in supports if support < weighted_entry), price * 0.985)
    tp2 = supports[1] if len(supports) > 1 and supports[1] < tp1 else weighted_entry * (1 - 2 * stop_distance_pct)
    tp1 = round_price(tp1, "down")
    tp2 = round_price(tp2, "down")
    if tp2 >= tp1:
        tp2 = round_price(tp1 * 0.985, "down")

    contracts_parts = split_contracts(total_contracts)
    weights = [0.5, 0.3, 0.2][:len(contracts_parts)]
    entries = []
    for index, contracts in enumerate(contracts_parts):
        price_i = entry_prices[index]
        entries.append({
            "order_id": f"po_{uuid.uuid4().hex[:12]}",
            "batch": index + 1,
            "weight": weights[index],
            "side": "short",
            "order_type": "limit",
            "price": price_i,
            "contracts": contracts,
            "notional_usdt": round(notional_from_contracts(contracts, price_i), 4),
            "fee_rate": MAKER_FEE_RATE
        })

    plan_id = f"plan_{uuid.uuid4().hex[:12]}"
    now = int(time.time())
    return {
        "ok": True,
        "status": "placeable",
        "strategy_mode": strategy_mode,
        "setup_checklist": setup.get("setup_checklist"),
        "plan": {
            "plan_id": plan_id,
            "created_at": utc_now(),
            "expires_at": datetime.fromtimestamp(now + PLAN_EXPIRY_SECONDS, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "exchange": "mexc",
            "symbol": SUPPORTED_SYMBOL,
            "instrument": MEXC_SYMBOL,
            "side": "short",
            "setup_type": setup["setup_type"],
            "reason": setup["reason"],
            "strategy_mode": strategy_mode,
            "practice": bool(setup.get("practice")),
            "setup_checklist": setup.get("setup_checklist"),
            "account_equity": round(equity, 4),
            "risk_pct": effective_risk_pct,
            "base_risk_pct": risk_pct,
            "risk_multiplier": risk_multiplier,
            "risk_amount_usdt": risk_amount,
            "max_loss_usdt": max_loss,
            "leverage": leverage,
            "weighted_entry": round_price(weighted_entry),
            "stop_loss": stop_loss,
            "stop_distance_pct": round(stop_distance_pct * 100, 4),
            "notional_usdt": round(notional, 4),
            "required_margin_usdt": round(required_margin, 4),
            "total_contracts": total_contracts,
            "entries": entries,
            "take_profits": [
                {"tp_id": f"tp_{uuid.uuid4().hex[:12]}", "price": tp1, "close_pct": 0.5, "status": "open"},
                {"tp_id": f"tp_{uuid.uuid4().hex[:12]}", "price": tp2, "close_pct": 1.0, "status": "open"}
            ],
            "invalidation": f"1h/4h 收回 {stop_loss} 上方，paper 空单失效。",
            "analysis_snapshot": {
                "timestamp": analysis["timestamp"],
                "provider": analysis["data_source"]["provider"],
                "price": analysis["price"]["current"],
                "ma30_dev_pct": analysis["ma"]["ma30_dev_pct"],
                "structure_4h": analysis["structure_4h"]["trend"],
                "weekly_trend": analysis["weekly"]["trend"],
                "funding_avg_8period_pct": analysis["funding"]["avg_8period_pct"]
            }
        }
    }

def upsert_pending_plan(state, plan):
    state["pending_plans"] = [
        item for item in state.get("pending_plans", [])
        if item.get("plan_id") != plan["plan_id"] and item.get("status") == "pending"
    ]
    stored_plan = dict(plan)
    stored_plan["status"] = "pending"
    state.setdefault("pending_plans", []).append(stored_plan)
