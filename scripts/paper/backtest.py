"""历史回测引擎：用真实 K 线数据检验策略的历史表现。

设计原则：
- **复用生产逻辑**：analysis 构造 → choose_short_setup → build_short_plan →
  execution.fill_entry_order / process_exits / close_position 全部走真实代码路径，
  保证回测行为与实盘一致（限价挂单、幂等撮合、止盈止损、复盘沉淀）。
- **数据近似标注**：历史资金费率不可得，用当前 ticker 费率近似（funding 维度）；
  周线趋势用日线聚合近似（weekly 维度）。结果中标注近似性。
- **零依赖**：纯标准库。

用法（API 层）：拉历史 K 线 → backtest_all(modes, klines) → 返回各策略统计。
"""

import json
import os
import threading
import time

from .constants import (
    DEFAULT_BALANCE,
    MAX_LEVERAGE,
    MEXC_SYMBOL,
    STANDARD_RISK_PCT,
    STRATEGY_MODES,
    PaperBotError,
)
from .control import (
    active_entry_orders,
    active_position,
    expire_stale_items,
)
from .execution import (
    fill_entry_order,
    process_exits,
    realized_pnl,
)
from .market import KLINE_INTERVALS, fetch_mexc
from .plan import build_short_plan
from .state import initial_state
from .utils import epoch_ms, utc_now

# 回测结果 TTL 缓存（拉历史 K 线 + 全策略回测较贵）
_BACKTEST_CACHE = {}
_BACKTEST_CACHE_LOCK = threading.Lock()
_BACKTEST_CACHE_TTL_SECONDS = 600

# 预热窗口：MA30 + range30 需要至少 30 根，留 buffer
DEFAULT_WARMUP = 60
# 每周 K 线数（1h 周期 168 根/周，日线聚合用 24）
HOURS_PER_DAY = 24


# ---------------------------------------------------------------------------
# 历史 K 线拉取（MEXC startTime 分页）
# ---------------------------------------------------------------------------

def fetch_history_klines(interval="Min60", days=30, ttl_seconds=_BACKTEST_CACHE_TTL_SECONDS):
    """分页拉取历史 K 线（时间升序）。fixture 模式跳过网络与缓存（测试隔离）。"""
    interval = str(interval or "Min60")
    if interval not in KLINE_INTERVALS:
        raise PaperBotError(f"interval must be one of {sorted(KLINE_INTERVALS)}.")
    try:
        days = max(1, min(int(days), 180))
    except (TypeError, ValueError):
        days = 30

    fixture = os.environ.get("PAPER_BOT_BACKTEST_FIXTURE")
    cache_key = f"bt:{interval}:{days}"
    if not fixture and ttl_seconds > 0:
        now = time.time()
        with _BACKTEST_CACHE_LOCK:
            cached = _BACKTEST_CACHE.get(cache_key)
            if cached and now - cached[0] < ttl_seconds:
                return cached[1]

    if fixture:
        with open(fixture, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if isinstance(data, dict) and "candles" in data:
            candles = data["candles"]
        else:
            candles = data
        return candles

    now_ms = epoch_ms()
    start_ms = now_ms - days * 24 * 3600 * 1000
    candles = []
    seen = set()
    cursor = start_ms
    while cursor < now_ms:
        data = fetch_mexc(
            f"contract/kline/{MEXC_SYMBOL}",
            interval=interval,
            startTime=cursor,
            limit=500,
        )
        if not isinstance(data, dict) or "time" not in data:
            raise PaperBotError("MEXC kline response is malformed.")
        times = data["time"]
        if not times:
            break
        for index in range(len(times)):
            t_ms = int(times[index]) * 1000
            if t_ms in seen:
                continue
            seen.add(t_ms)
            candles.append({
                "time": t_ms,
                "open": float(data["open"][index]),
                "high": float(data["high"][index]),
                "low": float(data["low"][index]),
                "close": float(data["close"][index]),
                "volume": float(data["vol"][index]),
            })
        candles.sort(key=lambda item: item["time"])
        last_t = candles[-1]["time"]
        if last_t <= cursor or len(times) < 500:
            break
        cursor = last_t + 1  # 下一页从最后一根之后

    if len(candles) < DEFAULT_WARMUP + 2:
        raise PaperBotError(f"insufficient klines for backtest: {len(candles)}.")

    if not fixture and ttl_seconds > 0:
        with _BACKTEST_CACHE_LOCK:
            _BACKTEST_CACHE[cache_key] = (time.time(), candles)
    return candles


def current_funding_approx():
    """当前资金费率近似值（历史费率不可得）。失败返回默认 0.001（0.1%）。"""
    try:
        data = fetch_mexc("contract/ticker", symbol=MEXC_SYMBOL)
        if isinstance(data, dict) and "fundingRate" in data:
            return float(data["fundingRate"])
    except PaperBotError:
        pass
    return 0.001


# ---------------------------------------------------------------------------
# analysis 轻量构造器（从 K 线窗口，兼容 analyze.py 输出字段）
# ---------------------------------------------------------------------------

def _ma(values, period):
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _trend_4h(klines, index):
    """4h 结构趋势：MA7 vs MA14 + 近 7 根斜率（近似 analyze.py 的取值）。"""
    closes = [klines[i]["close"] for i in range(max(0, index - 29), index + 1)]
    ma7 = _ma(closes, 7)
    ma14 = _ma(closes, 14)
    if ma7 is None or ma14 is None:
        return "横盘震荡"
    base = closes[0] or 1.0
    slope = (closes[-1] - closes[-7]) / closes[-7] if len(closes) >= 8 else 0.0
    if ma7 > ma14 * 1.001 and slope > 0.001:
        return "上升趋势"
    if ma7 < ma14 * 0.999 and slope < -0.001:
        return "下降趋势"
    return "横盘震荡"


def _weekly_trend_approx(klines, index):
    """周线趋势近似：按天聚合收盘价，比较近 7 日均值 vs 近 21 日均值。"""
    daily_closes = []
    day_bucket = None
    for i in range(max(0, index - 21 * HOURS_PER_DAY), index + 1):
        t = klines[i]["time"]
        day = t // (24 * 3600 * 1000)
        if day != day_bucket:
            day_bucket = day
            daily_closes.append(klines[i]["close"])
        else:
            daily_closes[-1] = klines[i]["close"]
    if len(daily_closes) < 8:
        return "横盘震荡"
    recent = daily_closes[-7:]
    window = daily_closes
    short_mean = sum(recent) / len(recent)
    long_mean = sum(window) / len(window)
    if short_mean < long_mean * 0.995:
        return "下降"
    if short_mean > long_mean * 1.005:
        return "上升"
    return "震荡"


def analysis_from_klines(klines, index, funding_approx=0.001):
    """用 index 及其之前的 K 线构造兼容 analysis 字典（字段与 analyze.py 对齐）。"""
    candle = klines[index]
    window = klines[max(0, index - 29): index + 1]
    closes = [c["close"] for c in window]

    ma7 = _ma(closes, 7) or candle["close"]
    ma14 = _ma(closes, 14) or candle["close"]
    ma30 = _ma(closes, 30) or candle["close"]

    price = candle["close"]
    change_24h = None
    if index >= HOURS_PER_DAY:
        change_24h = (price - klines[index - HOURS_PER_DAY]["close"]) / klines[index - HOURS_PER_DAY]["close"] * 100

    range_high = max(c["high"] for c in window)
    range_low = min(c["low"] for c in window)

    # ATR14（真实波幅均值近似）
    trs = []
    for i in range(max(0, index - 13), index + 1):
        high = klines[i]["high"]
        low = klines[i]["low"]
        prev_close = klines[i - 1]["close"] if i > 0 else low
        trs.append(max(high - low, abs(high - prev_close), abs(low - prev_close)))
    atr = sum(trs) / len(trs) if trs else (range_high - range_low) * 0.01

    recent_highs = [c["high"] for c in window[-5:]]
    recent_lows = [c["low"] for c in window[-5:]]
    resistances = sorted({round(max(recent_highs), 1), round(range_high, 1)}, reverse=True)
    supports = sorted({round(min(recent_lows), 1), round(range_low, 1)})

    volumes = [c["volume"] for c in window]
    avg_vol = sum(volumes) / len(volumes) if volumes else 1.0
    vol_ratio = candle["volume"] / avg_vol if avg_vol > 0 else 1.0

    ma30_dev_pct = (price - ma30) / ma30 * 100 if ma30 else 0.0

    return {
        "symbol": "BTCUSDT",
        "data_source": {"provider": "backtest", "instrument": MEXC_SYMBOL},
        "timestamp": utc_now(),
        "price": {
            "current": round(price, 1),
            "change_pct_24h": round(change_24h, 2) if change_24h is not None else 0.0,
        },
        "ma": {
            "ma7": round(ma7, 1),
            "ma14": round(ma14, 1),
            "ma30": round(ma30, 1),
            "ma30_dev_pct": round(ma30_dev_pct, 2),
        },
        "range_30d": {"high": round(range_high, 1), "low": round(range_low, 1)},
        "atr14": {
            "value": round(atr, 2),
            "pct_of_price": round(atr / price * 100, 2) if price else 0.0,
        },
        "levels": {"resistance": resistances, "support": supports},
        "structure_4h": {
            "trend": _trend_4h(klines, index),
            "key_zones": [],
        },
        "weekly": {"trend": _weekly_trend_approx(klines, index)},
        "funding": {
            "latest_pct": round(float(funding_approx) * 100, 4),
            "avg_8period_pct": round(float(funding_approx) * 100, 4),
            "description": "回测近似：使用当前费率",
        },
        "volume": {
            "volume_24h": round(candle["volume"], 2),
            "ratio_vs_30d_avg": round(vol_ratio, 2),
            "status": "缩量" if vol_ratio < 0.7 else ("放量" if vol_ratio > 1.3 else "正常"),
        },
    }


# ---------------------------------------------------------------------------
# 订单构造与回测主循环
# ---------------------------------------------------------------------------

def order_from_plan(plan, entry, candle_time_ms):
    """从计划的分档条目构造挂单（等价 command_place 的内存版）。"""
    return {
        "order_id": entry["order_id"],
        "plan_id": plan["plan_id"],
        "created_at": utc_now(),
        "created_at_ms": candle_time_ms,
        "created_candle_time": candle_time_ms,
        # 不设 expires_at：expire_stale_items 自动回退 created_at_ms + PLAN_EXPIRY_SECONDS，
        # 以历史蜡烛时间为基准（真实时钟是未来，不能直接用来算历史订单过期）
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
        "fee_rate": entry.get("fee_rate", 0.0),
        "strategy_mode": plan.get("strategy_mode"),
        "setup_type": plan.get("setup_type"),
        "plan_reason": plan.get("reason"),
        "setup_checklist": plan.get("setup_checklist"),
    }


def run_backtest(
    mode,
    klines,
    balance=DEFAULT_BALANCE,
    risk_pct=STANDARD_RISK_PCT,
    leverage=MAX_LEVERAGE,
    funding_approx=0.001,
    warmup=DEFAULT_WARMUP,
    include_trades=False,
):
    """对单个策略跑一遍历史回测。返回统计字典（含权益曲线；可选逐笔交易明细）。"""
    if mode not in STRATEGY_MODES:
        raise PaperBotError(f"unknown strategy mode: {mode}")
    state = initial_state(balance)
    state["settings"]["strategy_mode"] = mode

    signals = 0
    placed_orders = 0
    equity_curve = []
    peak = float(balance)
    max_drawdown = 0.0

    for i in range(warmup, len(klines)):
        candle = klines[i]
        now_ms = int(candle["time"])
        expire_stale_items(state, now_ms=now_ms)

        for order in state["open_orders"]:
            fill_entry_order(state, order, candle)
        process_exits(state, candle)

        if not active_position(state) and not active_entry_orders(state):
            try:
                analysis = analysis_from_klines(klines, i, funding_approx)
                payload = build_short_plan(state, analysis, risk_pct, leverage)
            except PaperBotError:
                continue
            if payload.get("status") == "placeable":
                plan = payload["plan"]
                signals += 1
                for entry in plan["entries"]:
                    state["open_orders"].append(order_from_plan(plan, entry, now_ms))
                    placed_orders += 1

        pos = active_position(state)
        unrealized = 0.0
        if pos:
            mark = float(candle["close"])
            unrealized = realized_pnl(
                pos["side"], pos["entry_price"], mark, pos["remaining_contracts"]
            )
        equity = float(state["cash_balance"]) + unrealized
        equity_curve.append({"time": candle["time"], "equity": round(equity, 4)})
        if equity > peak:
            peak = equity
        elif peak > 0:
            drawdown = (peak - equity) / peak * 100
            if drawdown > max_drawdown:
                max_drawdown = drawdown

    trades = state.get("closed_trades", [])
    wins = [t for t in trades if t.get("realized_pnl", 0) > 0]
    losses = [t for t in trades if t.get("realized_pnl", 0) <= 0]
    gross_win = sum(t["realized_pnl"] for t in wins)
    gross_loss = sum(abs(t["realized_pnl"]) for t in losses)

    start_price = klines[warmup]["close"]
    end_price = klines[-1]["close"]

    trades_detail = []
    if include_trades:
        for trade in trades:
            trades_detail.append({
                "trade_id": trade.get("trade_id"),
                "strategy_mode": trade.get("strategy_mode"),
                "setup_type": trade.get("setup_type"),
                "plan_reason": trade.get("plan_reason"),
                "entry_price": trade.get("entry_price"),
                "exit_price": trade.get("exit_price"),
                "realized_pnl": trade.get("realized_pnl"),
                "reason": trade.get("reason"),
                "opened_at": trade.get("opened_at"),
                "closed_at": trade.get("closed_at"),
                "plan_stop_loss": trade.get("plan_stop_loss"),
                "plan_take_profits": trade.get("plan_take_profits"),
            })

    return {
        "strategy_mode": mode,
        "ok": True,
        "interval": None,  # 由 API 层回填
        "days": None,      # 由 API 层回填
        "window": {"start": klines[warmup]["time"], "end": klines[-1]["time"],
                   "bars": len(klines) - warmup,
                   "price_change_pct": round((end_price - start_price) / start_price * 100, 2)},
        "signals": signals,               # 策略判定可挂单的次数
        "orders_placed": placed_orders,   # 挂单数（一计划最多 3 档）
        "trades": len(trades),            # 成交且已平仓笔数
        "wins": len(wins),
        "losses": len(losses),
        "win_rate_pct": round(len(wins) / len(trades) * 100, 1) if trades else 0.0,
        "net_pnl_usdt": round(sum(t["realized_pnl"] for t in trades), 4),
        "gross_win_usdt": round(gross_win, 4),
        "gross_loss_usdt": round(gross_loss, 4),
        "profit_factor": round(gross_win / gross_loss, 2) if gross_loss > 0 else None,
        "avg_pnl_usdt": round(sum(t["realized_pnl"] for t in trades) / len(trades), 4) if trades else 0.0,
        "final_equity": round(equity_curve[-1]["equity"], 4) if equity_curve else balance,
        "max_drawdown_pct": round(max_drawdown, 2),
        "equity_curve": equity_curve,
        "trades_detail": trades_detail,
        "notes": ["资金费率维度使用当前费率近似", "周线趋势使用日线聚合近似"]
        if mode in ("funding", "weekly", "combo") else [],
    }


def backtest_all(
    klines,
    modes=None,
    balance=DEFAULT_BALANCE,
    risk_pct=STANDARD_RISK_PCT,
    leverage=MAX_LEVERAGE,
    funding_approx=None,
    include_trades=False,
):
    """对多个策略（默认全部 10 个）跑回测，结果按净盈亏降序。"""
    if modes is None:
        modes = sorted(STRATEGY_MODES)
    if funding_approx is None:
        funding_approx = current_funding_approx()
    results = []
    for mode in modes:
        try:
            result = run_backtest(
                mode, klines,
                balance=balance, risk_pct=risk_pct, leverage=leverage,
                funding_approx=funding_approx,
                include_trades=include_trades,
            )
            results.append(result)
        except PaperBotError as exc:
            results.append({
                "ok": False, "strategy_mode": mode,
                "error": str(exc), "trades": 0,
            })
    results.sort(key=lambda item: (item.get("ok", False), item.get("net_pnl_usdt", 0.0)), reverse=True)
    return results
