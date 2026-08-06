"""经典策略：strict（魏神风格严格确认）与 practice（练习放宽）。"""

from ..checklist import evaluate_short_checklist
from ..constants import CALIBRATION_NEAR_HIGH_PCT
from .base import _placeable_payload, _wait_payload


def _rebound_entry_zone(analysis, price, resistances, zones):
    above_zones = [
        zone for zone in zones
        if float(zone.get("high", 0)) > price
    ]
    if above_zones:
        zone = above_zones[0]
        entry_low = max(float(zone["low"]), price * 1.002)
        entry_high = max(float(zone["high"]), entry_low * 1.006)
    elif resistances:
        entry_low = max(resistances[0], price * 1.003)
        entry_high = max(resistances[-1] if len(resistances) > 1 else resistances[0] * 1.01, entry_low * 1.01)
    else:
        entry_low = price * 1.006
        entry_high = price * 1.018
    return entry_low, entry_high


def _setup_classic(analysis, mode):
    """strict / practice 共用一套结构判断；practice 放宽确认并标注 practice。"""
    checklist = evaluate_short_checklist(analysis)
    flags = checklist["flags"]
    price = checklist["price"]
    trend4h = checklist["trend4h"]
    resistances = [float(value) for value in analysis["levels"].get("resistance", [])]
    zones = analysis["structure_4h"].get("key_zones", [])
    nearest_support = checklist["nearest_support"]

    def wait_payload(reason, blockers):
        return _wait_payload(reason, blockers, checklist, mode)

    def placeable_payload(setup_type, entry_zone, reason, invalid_above, practice=False):
        return _placeable_payload(setup_type, entry_zone, reason, invalid_above, checklist, mode, practice=practice)

    # 硬过滤：贴支撑且非下降趋势时不追空（practice 也保留，避免明显逆向）
    if not flags["not_chasing_support"]:
        return wait_payload(
            "现价贴近关键支撑且 4h 不是明确下降趋势，不追空。",
            ["not_chasing_support"],
        )

    if flags["broken_support"] and nearest_support:
        entry_low = nearest_support * 1.001
        entry_high = nearest_support * 1.008
        return placeable_payload(
            "breakdown_retest_short",
            (entry_low, entry_high),
            "价格跌破关键支撑后等待反抽失败。",
            nearest_support * 1.018,
        )

    # 标定增强：靠近压力区且非上升趋势 → 反弹做空（历史卖出常见于高位附近）
    if flags["near_resistance"] and not flags["trend_up"]:
        entry_low, entry_high = _rebound_entry_zone(analysis, price, resistances, zones)
        return placeable_payload(
            "resistance_rebound_short",
            (entry_low, entry_high),
            "现价接近压力区（标定：历史卖出约 55% 靠近短线高位），等待承压回落。",
            entry_high * 1.012,
        )

    if flags["trend_down"] or flags["weak_below_ma"]:
        entry_low, entry_high = _rebound_entry_zone(analysis, price, resistances, zones)
        return placeable_payload(
            "rebound_failure_short",
            (entry_low, entry_high),
            "4h/均线结构偏弱，等待反弹到压力区承压。",
            entry_high * 1.012,
        )

    if mode == "practice":
        # 练习模式：单均线弱势或更宽压力区即可出单；仍标 practice 供 UI 提示。
        if flags["weak_below_ma7"] or flags["near_resistance_practice"]:
            entry_low, entry_high = _rebound_entry_zone(analysis, price, resistances, zones)
            return placeable_payload(
                "practice_relaxed_short",
                (entry_low, entry_high),
                "练习模式放宽确认：仅要求单均线弱势或靠近压力区，用于熟悉挂单流程。",
                entry_high * 1.012,
                practice=True,
            )
        # 仍无结构时给出明确演示挂单（限价在现价上方），绝不伪装成 strict 信号。
        entry_low = price * 1.008
        entry_high = price * 1.02
        return placeable_payload(
            "practice_demo_short",
            (entry_low, entry_high),
            "练习模式演示草案：当前严格条件未满足，生成上方限价空单供你走完确认/成交流程。",
            entry_high * 1.012,
            practice=True,
        )

    missing = []
    if flags["near_resistance"] and flags["trend_up"]:
        missing.append(f"4h 非上升（现为{trend4h}，虽靠近压力区也不追空）")
    if not flags["trend_down"]:
        missing.append("4h 下降趋势")
    if not flags["weak_below_ma"]:
        missing.append("价格在 MA7+MA14 下方")
    if not flags["near_resistance"]:
        missing.append(f"接近压力区(≤{CALIBRATION_NEAR_HIGH_PCT*100:.0f}%)")
    if not flags["broken_support"]:
        missing.append("跌破关键支撑")
    # 去重保持顺序
    deduped = []
    for item in missing:
        if item not in deduped:
            deduped.append(item)
    return wait_payload(
        "短线空头确认不足，等待反弹压力或跌破支撑后再评估。"
        f"（还差：{'、'.join(deduped)}）",
        [c["id"] for c in checklist["checks"] if not c["passed"] and not c.get("informational")]
        + (["trend_not_up"] if flags["near_resistance"] and flags["trend_up"] else []),
    )
