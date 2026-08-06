"""独立因子策略：资金费率、量能、周线共振。"""

from ..checklist import evaluate_short_checklist
from ..constants import FUNDING_OVERHEAT_AVG_PCT, FUNDING_OVERHEAT_LATEST_PCT, VOLUME_SHRINK_RATIO, WEEKLY_DAILY_WEAK_MAX_MA14_DEV_PCT
from .base import _placeable_payload, _strategy_checklist, _wait_payload


def _setup_funding(analysis, mode):
    """资金费率偏向（Hummingbot funding 系）：多头持续付费过热时挂空。

    资金费率是独立于价格结构的过热信号：多头持续付费说明市场过度乐观，
    叠加价格承压（接近压力位或短线超买）时，回归概率升高。
    """
    base = evaluate_short_checklist(analysis)
    price = base["price"]
    funding = analysis.get("funding") or {}
    avg_pct = float(funding.get("avg_8period_pct") or 0)
    latest_pct = float(funding.get("latest_pct") or 0)
    ma7 = float(analysis["ma"]["ma7"])
    ma7_dev = round((price - ma7) / ma7 * 100, 2)
    atr = float((analysis.get("atr14") or {}).get("value") or 0)
    resistances = [float(v) for v in analysis["levels"].get("resistance", [])]
    nearest_resistance = resistances[0] if resistances else None
    not_strong_up = not base["flags"]["trend_up"]
    overheated = avg_pct >= FUNDING_OVERHEAT_AVG_PCT
    latest_hot = latest_pct >= FUNDING_OVERHEAT_LATEST_PCT
    near_resistance = bool(
        nearest_resistance
        and nearest_resistance >= price
        and (nearest_resistance - price) / price <= 0.02
    )
    short_overbought = ma7_dev >= 1.0
    price_under_pressure = near_resistance or short_overbought

    checks = [
        {
            "id": "funding_overheated",
            "label": f"多头持续付费过热（8期均值 ≥ +{FUNDING_OVERHEAT_AVG_PCT:.2f}%）",
            "passed": overheated,
            "detail": f"8 期均值 {avg_pct:+.4f}%；最新 {latest_pct:+.4f}%（{funding.get('description', '--')}）",
            "gap_pct": round(avg_pct, 4),
        },
        {
            "id": "latest_funding_hot",
            "label": "最新费率仍偏多（参考）",
            "passed": True,
            "detail": (
                f"最新费率 {latest_pct:+.4f}% 仍显著为正，过热未退"
                if latest_hot
                else f"最新费率 {latest_pct:+.4f}% 已回落，过热可能正在消退"
            ),
            "gap_pct": round(latest_pct, 4),
            "informational": True,
        },
        {
            "id": "price_under_pressure",
            "label": "价格承压（接近压力位或短线超买）",
            "passed": price_under_pressure,
            "detail": (
                "接近压力位且短线偏离 MA7 偏高"
                if near_resistance and short_overbought
                else ("接近压力位" if near_resistance else f"短线偏离 MA7 {ma7_dev:+.2f}%")
            ),
            "gap_pct": ma7_dev,
        },
        {
            "id": "not_strong_uptrend",
            "label": "4h 非上升趋势",
            "passed": not_strong_up,
            "detail": f"当前 4h 结构：{base['trend4h']}（强上升趋势不逆势做空）",
            "gap_pct": None,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "资金费率偏向：多头持续付费过热 + 价格承压时挂空。费率是独立于价格的过热信号。",
        {"funding_overheated": overheated, "price_under_pressure": price_under_pressure},
    )
    if not not_strong_up:
        return _wait_payload("4h 处于上升趋势，资金费率策略不逆势做空。", ["not_strong_uptrend"], checklist, mode)
    if not overheated:
        return _wait_payload(
            f"资金费率未过热（8期均值 {avg_pct:+.4f}%，需 ≥ +{FUNDING_OVERHEAT_AVG_PCT:.2f}%），等待多头过度付费。",
            ["funding_overheated"],
            checklist,
            mode,
        )
    if not price_under_pressure:
        return _wait_payload(
            "资金费率过热但价格未承压（远离压力位且未超买），等待价格反弹到压力区。",
            ["price_under_pressure"],
            checklist,
            mode,
        )
    entry_low = price * 1.003
    entry_high = entry_low + max(atr * 0.5, price * 0.007)
    invalid_above = max(entry_high * 1.012, (nearest_resistance or 0) * 1.003) if nearest_resistance else entry_high * 1.015
    return _placeable_payload(
        "funding_overheated_short",
        (entry_low, entry_high),
        f"资金费率过热（8期均值 {avg_pct:+.4f}%）+ 价格承压，上方挂限价空等回落。",
        invalid_above,
        checklist,
        mode,
    )

def _setup_volume(analysis, mode):
    """缩量反弹空（Freqtrade 量价系）：反弹但缩量 = 动能衰竭，在均线/压力位挂空。"""
    base = evaluate_short_checklist(analysis)
    flags = base["flags"]
    price = base["price"]
    ma7 = float(analysis["ma"]["ma7"])
    ma14 = float(analysis["ma"]["ma14"])
    volume = analysis.get("volume") or {}
    vol_ratio = float(volume.get("ratio_vs_30d_avg") or 1.0)
    vol_status = volume.get("status", "--")
    atr = float((analysis.get("atr14") or {}).get("value") or 0)
    resistances = [float(v) for v in analysis["levels"].get("resistance", [])]
    not_strong_up = not flags["trend_up"]
    below_ma14 = price < ma14
    near_ma7 = bool(ma7 >= price and (ma7 - price) / price * 100 <= 2.0) or bool(ma7 > price and (ma7 - price) / ma7 * 100 <= 2.0)
    rebound_to_ma = near_ma7
    shrunk = vol_ratio < VOLUME_SHRINK_RATIO

    checks = [
        {
            "id": "volume_shrunk",
            "label": f"缩量（量比 < {VOLUME_SHRINK_RATIO}）",
            "passed": shrunk,
            "detail": f"24h 量比 {vol_ratio:.2f}（{vol_status}）；缩量反弹=动能衰竭",
            "gap_pct": round(vol_ratio, 2),
        },
        {
            "id": "not_strong_uptrend",
            "label": "4h 非上升趋势",
            "passed": not_strong_up,
            "detail": f"当前 4h 结构：{base['trend4h']}",
            "gap_pct": None,
        },
        {
            "id": "below_or_rebounding_to_ma",
            "label": "价格在 MA14 下方或反弹至 MA7",
            "passed": below_ma14 or rebound_to_ma,
            "detail": (
                f"现价 {price:.1f} 在 MA14 {ma14:.1f} 下方，弱势确认"
                if below_ma14
                else (f"现价反弹接近 MA7 {ma7:.1f}，遇均线压力" if rebound_to_ma else f"现价 {price:.1f} 高于 MA14 {ma14:.1f} 且远离 MA7")
            ),
            "gap_pct": round((price - ma14) / ma14 * 100, 2),
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "缩量反弹空：价格反弹但量能萎缩=动能衰竭，在均线/压力位挂限价空。",
    )
    if not not_strong_up:
        return _wait_payload("4h 处于上升趋势，缩量策略不做逆势空。", ["not_strong_uptrend"], checklist, mode)
    if not shrunk:
        return _wait_payload(
            f"未缩量（量比 {vol_ratio:.2f}，需 < {VOLUME_SHRINK_RATIO}），等待反弹动能衰竭。",
            ["volume_shrunk"],
            checklist,
            mode,
        )
    if not (below_ma14 or rebound_to_ma):
        return _wait_payload(
            "价格未在 MA14 下方也未反弹至 MA7，缺少均线压力参考。",
            ["below_or_rebounding_to_ma"],
            checklist,
            mode,
        )
    if rebound_to_ma and ma7 > price:
        entry_low = max(ma7 * 0.998, price * 1.002)
        entry_high = ma7 * 1.005
    else:
        entry_low = price * 1.003
        entry_high = entry_low + max(atr * 0.4, price * 0.006)
    invalid_above = max(ma14 * 1.004, entry_high * 1.012)
    return _placeable_payload(
        "volume_shrunk_rebound_short",
        (entry_low, entry_high),
        f"缩量反弹（量比 {vol_ratio:.2f}）+ 均线压力，挂限价空等回落。",
        invalid_above,
        checklist,
        mode,
    )

def _setup_weekly(analysis, mode):
    """周线共振空：周线下降 + 日线弱势共振，大级别过滤提升波段胜率。"""
    base = evaluate_short_checklist(analysis)
    flags = base["flags"]
    price = base["price"]
    ma14 = float(analysis["ma"]["ma14"])
    weekly = analysis.get("weekly") or {}
    w_trend = str(weekly.get("trend") or "")
    w_range = weekly.get("range_8w") or {}
    w_high = float(w_range.get("high") or 0)
    atr = float((analysis.get("atr14") or {}).get("value") or 0)
    resistances = [float(v) for v in analysis["levels"].get("resistance", [])]
    weekly_down = "下降" in w_trend
    below_ma14 = price < ma14
    ma14_dev = round((price - ma14) / ma14 * 100, 2)
    daily_weak = below_ma14 and ma14_dev <= WEEKLY_DAILY_WEAK_MAX_MA14_DEV_PCT
    not_strong_up = not flags["trend_up"]
    broken_or_near_support = flags["broken_support"] or flags["near_support"]

    checks = [
        {
            "id": "weekly_down",
            "label": "周线下降趋势",
            "passed": weekly_down,
            "detail": f"周线趋势：{w_trend or '--'}（大级别共振过滤）",
            "gap_pct": None,
        },
        {
            "id": "daily_weak",
            "label": f"日线弱势（MA14 下方且偏离 ≤ {WEEKLY_DAILY_WEAK_MAX_MA14_DEV_PCT:.1f}%）",
            "passed": daily_weak,
            "detail": (
                f"现价在 MA14 下方 {abs(ma14_dev):.2f}%，弱势确认"
                if daily_weak
                else (f"现价高于 MA14 {ma14_dev:+.2f}%" if not below_ma14 else f"现价偏离 MA14 过远（{ma14_dev:.2f}%）")
            ),
            "gap_pct": ma14_dev,
        },
        {
            "id": "not_strong_uptrend_4h",
            "label": "4h 非上升趋势",
            "passed": not_strong_up,
            "detail": f"当前 4h 结构：{base['trend4h']}",
            "gap_pct": None,
        },
        {
            "id": "structure_confirm",
            "label": "结构确认（跌破支撑或贴近支撑）",
            "passed": broken_or_near_support,
            "detail": "已跌破或贴近关键支撑" if broken_or_near_support else "未跌破支撑，等待结构确认",
            "gap_pct": None,
            "informational": True,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "周线共振空：周线下降 + 日线弱势 + 4h 非上升，大级别过滤提升波段空胜率。",
    )
    if not weekly_down:
        return _wait_payload(f"周线非下降趋势（现为 {w_trend or '--'}），缺少大级别共振。", ["weekly_down"], checklist, mode)
    if not not_strong_up:
        return _wait_payload("4h 处于上升趋势，周线策略不逆势做空。", ["not_strong_uptrend_4h"], checklist, mode)
    if not daily_weak:
        return _wait_payload(
            "日线未弱势（价格不在 MA14 下方或偏离过远），等待日线确认。",
            ["daily_weak"],
            checklist,
            mode,
        )
    entry_low = price * 1.003
    entry_high = entry_low + max(atr * 0.6, price * 0.01)
    invalid_above = max(entry_high * 1.015, (w_high or 0) * 1.003) if w_high else entry_high * 1.015
    return _placeable_payload(
        "weekly_resonance_short",
        (entry_low, entry_high),
        f"周线下降 + 日线弱势共振，反抽区挂限价空（波段型）。",
        invalid_above,
        checklist,
        mode,
    )
