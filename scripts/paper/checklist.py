"""做空条件结构化评估（供 UI 展示差哪一条）。"""

from .constants import CALIBRATION_NEAR_HIGH_PCT, CALIBRATION_PRACTICE_NEAR_RESISTANCE_PCT
from .utils import _pct_gap


def evaluate_short_checklist(analysis):
    """结构化评估做空条件，供 UI 展示差哪一条。"""
    price = float(analysis["price"]["current"])
    trend4h = str(analysis["structure_4h"]["trend"])
    supports = [float(value) for value in analysis["levels"].get("support", [])]
    resistances = [float(value) for value in analysis["levels"].get("resistance", [])]
    ma7 = float(analysis["ma"]["ma7"])
    ma14 = float(analysis["ma"]["ma14"])
    ma30 = float(analysis["ma"].get("ma30") or 0) or None
    ma30_dev = analysis["ma"].get("ma30_dev_pct")

    nearest_support = supports[0] if supports else None
    nearest_resistance = resistances[0] if resistances else None
    dist_support_pct = _pct_gap(price, nearest_support, above=False) if nearest_support and nearest_support < price else None
    dist_resist_pct = _pct_gap(price, nearest_resistance, above=True) if nearest_resistance and nearest_resistance >= price else None
    if nearest_resistance and nearest_resistance < price:
        dist_resist_pct = round((price - nearest_resistance) / price * 100, 3)

    near_support = bool(
        nearest_support and nearest_support < price and (price - nearest_support) / price <= 0.012
    )
    broken_support = bool(nearest_support and price < nearest_support * 0.998)
    weak_below_ma = price < ma7 and price < ma14
    weak_below_ma7 = price < ma7
    trend_down = trend4h == "下降趋势"
    trend_up = "上升" in trend4h
    near_resistance = bool(
        nearest_resistance
        and nearest_resistance >= price
        and (nearest_resistance - price) / price <= CALIBRATION_NEAR_HIGH_PCT
    )
    near_resistance_practice = bool(
        nearest_resistance
        and nearest_resistance >= price
        and (nearest_resistance - price) / price <= CALIBRATION_PRACTICE_NEAR_RESISTANCE_PCT
    )
    not_chasing_support = not (near_support and not trend_down)

    checks = [
        {
            "id": "not_chasing_support",
            "label": "不在支撑附近追空",
            "passed": not_chasing_support,
            "detail": (
                f"现价贴近支撑 {nearest_support}（距 {dist_support_pct}%）且 4h 非下降，禁止追空"
                if not not_chasing_support
                else (f"距支撑 {dist_support_pct}%" if dist_support_pct is not None else "无近端支撑压力")
            ),
            "gap_pct": dist_support_pct,
        },
        {
            "id": "breakdown",
            "label": "跌破关键支撑",
            "passed": broken_support,
            "detail": (
                f"已跌破支撑 {nearest_support}"
                if broken_support
                else (
                    f"未跌破；最近支撑 {nearest_support}，上方约 {dist_support_pct}%"
                    if nearest_support and dist_support_pct is not None
                    else "缺少可用支撑位"
                )
            ),
            "gap_pct": dist_support_pct,
            "level": nearest_support,
        },
        {
            "id": "trend_4h",
            "label": "4h 下降趋势",
            "passed": trend_down,
            "detail": f"当前 4h 结构：{trend4h}",
            "gap_pct": None,
        },
        {
            "id": "below_ma_pair",
            "label": "价格在 MA7 与 MA14 下方",
            "passed": weak_below_ma,
            "detail": (
                f"现价 {price:.1f}；MA7 {ma7:.1f}（{'下方' if price < ma7 else '上方 ' + str(round((price-ma7)/ma7*100, 2)) + '%'}）；"
                f"MA14 {ma14:.1f}（{'下方' if price < ma14 else '上方 ' + str(round((price-ma14)/ma14*100, 2)) + '%'}）"
            ),
            "gap_pct": round((price - ma7) / ma7 * 100, 3) if price >= ma7 else round((price - ma14) / ma14 * 100, 3) if price >= ma14 else 0.0,
        },
        {
            "id": "near_resistance",
            "label": f"接近压力区（≤{CALIBRATION_NEAR_HIGH_PCT*100:.0f}%）",
            "passed": near_resistance,
            "detail": (
                f"距阻力 {nearest_resistance} 约 {dist_resist_pct}%"
                if nearest_resistance and dist_resist_pct is not None
                else "缺少可用阻力位"
            ),
            "gap_pct": dist_resist_pct,
            "level": nearest_resistance,
        },
    ]
    if ma30 is not None:
        checks.append({
            "id": "ma30_context",
            "label": "MA30 背景（参考）",
            "passed": True,
            "detail": f"MA30 {ma30:.1f}；偏离 {ma30_dev if ma30_dev is not None else round((price-ma30)/ma30*100, 2)}%",
            "gap_pct": float(ma30_dev) if ma30_dev is not None else _pct_gap(price, ma30, above=False),
            "informational": True,
        })

    passed_core = sum(1 for c in checks if c["passed"] and not c.get("informational"))
    return {
        "price": price,
        "trend4h": trend4h,
        "nearest_support": nearest_support,
        "nearest_resistance": nearest_resistance,
        "flags": {
            "near_support": near_support,
            "broken_support": broken_support,
            "weak_below_ma": weak_below_ma,
            "weak_below_ma7": weak_below_ma7,
            "trend_down": trend_down,
            "trend_up": trend_up,
            "near_resistance": near_resistance,
            "near_resistance_practice": near_resistance_practice,
            "not_chasing_support": not_chasing_support,
        },
        "checks": checks,
        "passed_count": passed_core,
        "total_count": sum(1 for c in checks if not c.get("informational")),
        "calibration_note": (
            "标定参考：魏神历史卖出成交约 55% 靠近 24h 高点 2% 内；"
            "仅约 43% 同时低于 MA7+MA14。strict 保留质量过滤，practice 放宽练流程。"
        ),
    }
