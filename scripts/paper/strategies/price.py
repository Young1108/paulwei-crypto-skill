"""价格/均线/结构类策略：均值回归、趋势跟随、突破、网格。"""

from ..checklist import evaluate_short_checklist
from ..constants import BREAKOUT_PROXIMITY_PCT, GRID_MIN_RANGE_PCT, MEANREV_MA30_DEV_PCT, MEANREV_MA7_DEV_PCT, TREND_PULLBACK_MAX_PCT
from .base import _placeable_payload, _strategy_checklist, _wait_payload


def _setup_meanrev(analysis, mode):
    """均值回归（Freqtrade 风格）：短线超买时在上方挂限价空，等价格回落向均线。

    强上升趋势中保持观望，不做逆势空。
    """
    base = evaluate_short_checklist(analysis)
    price = base["price"]
    ma7 = float(analysis["ma"]["ma7"])
    ma30 = float(analysis["ma"].get("ma30") or 0) or None
    ma7_dev = round((price - ma7) / ma7 * 100, 2)
    ma30_dev = float(analysis["ma"].get("ma30_dev_pct") or 0)
    high30 = float((analysis.get("range_30d") or {}).get("high") or 0)
    atr = float((analysis.get("atr14") or {}).get("value") or 0)
    overbought_short = ma7_dev >= MEANREV_MA7_DEV_PCT
    overbought_daily = ma30 is not None and ma30_dev >= MEANREV_MA30_DEV_PCT
    not_strong_up = not base["flags"]["trend_up"]

    checks = [
        {
            "id": "overbought_ma7",
            "label": f"短线超买（偏离 MA7 ≥ +{MEANREV_MA7_DEV_PCT:.0f}%）",
            "passed": overbought_short,
            "detail": f"现价偏离 MA7 {ma7_dev:+.2f}%（阈值 +{MEANREV_MA7_DEV_PCT:.0f}%）",
            "gap_pct": ma7_dev,
        },
        {
            "id": "overbought_ma30",
            "label": "日线热度（参考）",
            "passed": True,
            "detail": (
                f"MA30 偏离 {ma30_dev:+.2f}%，日线偏热，回归胜率更高"
                if overbought_daily
                else f"MA30 偏离 {ma30_dev:+.2f}%（未达 +{MEANREV_MA30_DEV_PCT:.0f}% 过热线），仅按短线超买处理"
            ),
            "gap_pct": ma30_dev,
            "informational": True,
        },
        {
            "id": "not_strong_uptrend",
            "label": "4h 非上升趋势",
            "passed": not_strong_up,
            "detail": f"当前 4h 结构：{base['trend4h']}（上升趋势不逆势做空）",
            "gap_pct": None,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "均值回归：短线超买后在上方挂限价空，等回落向 MA7/MA30。上升趋势中观望。",
        {"overbought_short": overbought_short, "overbought_daily": overbought_daily},
    )
    if not not_strong_up:
        return _wait_payload("4h 处于上升趋势，均值回归策略不逆势做空。", ["not_strong_uptrend"], checklist, mode)
    if not overbought_short:
        return _wait_payload(
            f"短线未超买（偏离 MA7 {ma7_dev:+.2f}%，需 ≥ +{MEANREV_MA7_DEV_PCT:.0f}%），等待冲高再挂空。",
            ["overbought_ma7"],
            checklist,
            mode,
        )
    entry_low = price * 1.003
    entry_high = entry_low + max(atr * 0.5, price * 0.007)
    invalid_above = max(entry_high * 1.012, high30 * 1.003) if high30 else entry_high * 1.015
    return _placeable_payload(
        "meanrev_overbought_short",
        (entry_low, entry_high),
        f"短线超买（偏离 MA7 {ma7_dev:+.2f}%），上方挂限价空等回落。",
        invalid_above,
        checklist,
        mode,
    )

def _setup_trend(analysis, mode):
    """趋势跟随（双均线 + 4h 结构）：弱势确认后回抽 MA7 挂限价空。"""
    base = evaluate_short_checklist(analysis)
    flags = base["flags"]
    price = base["price"]
    ma7 = float(analysis["ma"]["ma7"])
    ma14 = float(analysis["ma"]["ma14"])
    trend_down = flags["trend_down"]
    below_pair = flags["weak_below_ma"]
    ma7_gap_pct = round((ma7 - price) / price * 100, 2) if price < ma7 else None
    pullback_room = price < ma7 and ma7_gap_pct is not None and ma7_gap_pct <= TREND_PULLBACK_MAX_PCT
    not_chasing = flags["not_chasing_support"]

    checks = [
        {
            "id": "trend_4h_down",
            "label": "4h 下降趋势",
            "passed": trend_down,
            "detail": f"当前 4h 结构：{base['trend4h']}",
            "gap_pct": None,
        },
        {
            "id": "below_ma_pair",
            "label": "价格在 MA7 与 MA14 下方",
            "passed": below_pair,
            "detail": f"现价 {price:.1f}；MA7 {ma7:.1f}；MA14 {ma14:.1f}",
            "gap_pct": round((price - ma7) / ma7 * 100, 2) if price >= ma7 else 0.0,
        },
        {
            "id": "pullback_room",
            "label": f"回抽空间合理（距 MA7 ≤ {TREND_PULLBACK_MAX_PCT:.1f}%）",
            "passed": pullback_room,
            "detail": (
                f"现价在 MA7 下方 {ma7_gap_pct}%，回抽挂单有机会成交"
                if pullback_room
                else (
                    f"现价偏离 MA7 过远（{ma7_gap_pct}%），回抽概率低"
                    if ma7_gap_pct is not None
                    else "现价不在 MA7 下方"
                )
            ),
            "gap_pct": ma7_gap_pct,
        },
        {
            "id": "not_chasing_support",
            "label": "不在支撑附近追空",
            "passed": not_chasing,
            "detail": "未贴近关键支撑" if not_chasing else "贴近支撑，禁止追空",
            "gap_pct": None,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "趋势跟随：双均线弱势 + 4h 下降确认后，回抽 MA7 附近挂限价空，不追价。",
    )
    if not not_chasing:
        return _wait_payload("现价贴近关键支撑，趋势策略不追空。", ["not_chasing_support"], checklist, mode)
    missing = []
    if not trend_down:
        missing.append("4h 下降趋势")
    if not below_pair:
        missing.append("价格在 MA7+MA14 下方")
    if below_pair and not pullback_room:
        missing.append(f"回抽空间（距 MA7 ≤ {TREND_PULLBACK_MAX_PCT:.1f}%）")
    if missing:
        return _wait_payload(
            f"趋势条件未齐（还差：{'、'.join(missing)}）。",
            [c["id"] for c in checks if not c["passed"]],
            checklist,
            mode,
        )
    entry_low = max(ma7 * 0.997, price * 1.002)
    entry_high = ma7 * 1.005
    invalid_above = max(ma14 * 1.004, entry_high * 1.012)
    return _placeable_payload(
        "trend_pullback_short",
        (entry_low, entry_high),
        "双均线弱势 + 4h 下降，回抽 MA7 附近挂限价空。",
        invalid_above,
        checklist,
        mode,
    )

def _setup_breakout(analysis, mode):
    """突破做空（海龟式）：临近或跌破 30 日低点时，在破位反抽区挂限价空。

    限价卖单低于现价会立即成交（变追单），所以挂单价始终在现价上方。
    """
    base = evaluate_short_checklist(analysis)
    flags = base["flags"]
    price = base["price"]
    low30 = float((analysis.get("range_30d") or {}).get("low") or 0)
    ref_low = low30 or base["nearest_support"] or 0
    broken = bool(ref_low) and price < ref_low * 1.001
    proximity_pct = round((price - ref_low) / price * 100, 2) if ref_low and price >= ref_low else None
    near_low = bool(ref_low) and not broken and proximity_pct is not None and proximity_pct <= BREAKOUT_PROXIMITY_PCT
    trend_down = flags["trend_down"]

    checks = [
        {
            "id": "near_or_broken_low30",
            "label": f"临近/跌破 30 日低点（≤{BREAKOUT_PROXIMITY_PCT:.0f}%）",
            "passed": broken or near_low,
            "detail": (
                f"已跌破 30 日低点 {ref_low}"
                if broken
                else (
                    f"距 30 日低点 {ref_low} 约 {proximity_pct}%"
                    if proximity_pct is not None
                    else "缺少 30 日低点数据"
                )
            ),
            "gap_pct": proximity_pct,
        },
        {
            "id": "trend_4h_down",
            "label": "4h 下降趋势（破位确认）",
            "passed": trend_down,
            "detail": f"当前 4h 结构：{base['trend4h']}",
            "gap_pct": None,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "突破做空（海龟式）：跌破 30 日低点后的反抽是最可靠的空头入场；临近破位可预挂反抽单。",
        {"broken_low30": broken, "near_low30": near_low},
    )
    if not ref_low:
        return _wait_payload("缺少 30 日低点数据，无法评估突破位。", ["near_or_broken_low30"], checklist, mode)
    if broken:
        entry_low = max(ref_low * 1.0005, price * 1.002)
        entry_high = ref_low * 1.006
        invalid_above = ref_low * 1.02
        return _placeable_payload(
            "breakout_retest_short",
            (entry_low, entry_high),
            f"价格已跌破 30 日低点 {ref_low}，挂破位反抽区空单。",
            invalid_above,
            checklist,
            mode,
        )
    if near_low and trend_down:
        entry_low = price * 1.002
        entry_high = price * 1.008
        invalid_above = ref_low * 1.02
        return _placeable_payload(
            "breakout_anticipation_short",
            (entry_low, entry_high),
            f"临近 30 日低点（约 {proximity_pct}%）且 4h 下降，预挂破位反抽空（海龟式）。",
            invalid_above,
            checklist,
            mode,
        )
    missing = []
    if not (broken or near_low):
        missing.append(f"临近 30 日低点（现距 {proximity_pct if proximity_pct is not None else '--'}%）")
    if near_low and not trend_down:
        missing.append("4h 下降趋势确认")
    return _wait_payload(
        f"突破条件未齐（还差：{'、'.join(missing)}）。",
        [c["id"] for c in checks if not c["passed"]],
        checklist,
        mode,
    )

def _setup_grid(analysis, mode):
    """做空网格（Hummingbot 风格）：震荡区间上半部分批挂空，吃回落波动。

    高风险练习型策略：标 practice=True，观望后不冷却，方便反复演练。
    """
    base = evaluate_short_checklist(analysis)
    price = base["price"]
    high30 = float((analysis.get("range_30d") or {}).get("high") or 0)
    low30 = float((analysis.get("range_30d") or {}).get("low") or 0)
    atr = float((analysis.get("atr14") or {}).get("value") or 0)
    range_pct = round((high30 - low30) / low30 * 100, 2) if low30 else 0.0
    ranging = "上升" not in base["trend4h"] and "下降" not in base["trend4h"]
    wide_enough = range_pct >= GRID_MIN_RANGE_PCT
    room_above = bool(high30) and high30 > price * 1.01

    checks = [
        {
            "id": "ranging_market",
            "label": "4h 区间震荡",
            "passed": ranging,
            "detail": f"当前 4h 结构：{base['trend4h']}（网格需要震荡市，单边市禁用）",
            "gap_pct": None,
        },
        {
            "id": "range_wide_enough",
            "label": f"30 日区间 ≥ {GRID_MIN_RANGE_PCT:.0f}%",
            "passed": wide_enough,
            "detail": f"30 日区间 {range_pct}%（{low30} ~ {high30}）",
            "gap_pct": range_pct,
        },
        {
            "id": "room_above",
            "label": "上方有挂单空间",
            "passed": room_above,
            "detail": (
                f"30 日高点 {high30}，现价上方有约 {round((high30 - price) / price * 100, 2)}% 空间"
                if room_above
                else "现价已贴近 30 日高点，无网格空间"
            ),
            "gap_pct": round((high30 - price) / price * 100, 2) if high30 else None,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "做空网格：震荡区间上半部分批挂空，吃回落波动。单边趋势市禁用；高风险，仅作练习。",
    )
    if ranging and wide_enough and room_above:
        spacing = max(atr * 0.5, price * 0.006)
        entry_low = price * 1.008
        entry_high = min(entry_low + 2 * spacing, high30 * 0.995)
        if entry_high <= entry_low:
            entry_high = entry_low * 1.012
        invalid_above = high30 * 1.006
        return _placeable_payload(
            "grid_range_short",
            (entry_low, entry_high),
            f"震荡市做空网格：区间上半部（间距约 {round(spacing / price * 100, 2)}%）分批挂空吃回落（高风险练习型）。",
            invalid_above,
            checklist,
            mode,
            practice=True,
        )
    missing = []
    if not ranging:
        missing.append("4h 区间震荡")
    if not wide_enough:
        missing.append(f"30 日区间 ≥ {GRID_MIN_RANGE_PCT:.0f}%（现 {range_pct}%）")
    if not room_above:
        missing.append("上方挂单空间")
    return _wait_payload(
        f"网格条件未齐（还差：{'、'.join(missing)}）。",
        [c["id"] for c in checks if not c["passed"]],
        checklist,
        mode,
    )
