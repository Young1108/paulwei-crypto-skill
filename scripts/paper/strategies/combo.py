"""多因子共振策略（三维共振入场 + 共振强度联动仓位）。"""

from ..checklist import evaluate_short_checklist
from ..constants import COMBO_MIN_CONFLUENCE, COMBO_RISK_MULTIPLIERS, FUNDING_OVERHEAT_AVG_PCT, VOLUME_SHRINK_RATIO
from .base import _placeable_payload, _strategy_checklist, _wait_payload


def _setup_combo(analysis, mode):
    """多因子共振（对应 Paul Wei「三维共振入场」理念）：

    价格结构 / 资金费率 / 量能 / 周线 四个独立维度中，
    至少 COMBO_MIN_CONFLUENCE 个同时确认做空信号才出单。
    多个正交因子同时指向同一方向时，胜率显著高于单一价格结构判断。
    """
    base = evaluate_short_checklist(analysis)
    flags = base["flags"]
    price = base["price"]
    ma7 = float(analysis["ma"]["ma7"])
    ma14 = float(analysis["ma"]["ma14"])
    ma7_dev = round((price - ma7) / ma7 * 100, 2)
    ma14_dev = round((price - ma14) / ma14 * 100, 2)
    funding = analysis.get("funding") or {}
    avg_funding = float(funding.get("avg_8period_pct") or 0)
    volume = analysis.get("volume") or {}
    vol_ratio = float(volume.get("ratio_vs_30d_avg") or 1.0)
    vol_status = volume.get("status", "--")
    weekly = analysis.get("weekly") or {}
    w_trend = str(weekly.get("trend") or "")
    high30 = float((analysis.get("range_30d") or {}).get("high") or 0)
    atr = float((analysis.get("atr14") or {}).get("value") or 0)
    resistances = [float(v) for v in analysis["levels"].get("resistance", [])]
    nearest_resistance = resistances[0] if resistances else None

    # ── 四个因子维度的核心做空信号 ──────────────────────────
    # 1) 价格结构偏弱：双均线下方 / 破位 / 压力区承压，任一即算
    struct_weak = bool(
        flags["weak_below_ma"]
        or flags["broken_support"]
        or (flags["near_resistance"] and not flags["trend_up"])
    )
    # 2) 资金费率过热：多头持续付费 = 市场过度乐观
    funding_hot = avg_funding >= FUNDING_OVERHEAT_AVG_PCT
    # 3) 缩量：反弹量能萎缩 = 动能衰竭
    volume_shrunk = vol_ratio < VOLUME_SHRINK_RATIO
    # 4) 周线下降：大级别方向向下
    weekly_down = "下降" in w_trend

    # 4h 强上升趋势是硬过滤：任何共振都不逆势做空
    not_strong_up = not flags["trend_up"]

    confluence = sum([struct_weak, funding_hot, volume_shrunk, weekly_down])
    confluence_names = [
        name for name, ok in [
            ("价格结构", struct_weak),
            ("资金费率", funding_hot),
            ("量能", volume_shrunk),
            ("周线", weekly_down),
        ]
        if ok
    ]

    checks = [
        {
            "id": "factor_structure",
            "label": "价格结构偏弱",
            "passed": struct_weak,
            "detail": (
                "双均线下方/破位/压力区承压，至少一项成立"
                if struct_weak
                else "价格在均线上方且未破位、远离压力区"
            ),
            "gap_pct": ma7_dev,
        },
        {
            "id": "factor_funding",
            "label": f"资金费率过热（≥ +{FUNDING_OVERHEAT_AVG_PCT:.2f}%）",
            "passed": funding_hot,
            "detail": f"8 期均值 {avg_funding:+.4f}%（多头持续付费=过热）",
            "gap_pct": round(avg_funding, 4),
        },
        {
            "id": "factor_volume",
            "label": f"缩量（量比 < {VOLUME_SHRINK_RATIO}）",
            "passed": volume_shrunk,
            "detail": f"24h 量比 {vol_ratio:.2f}（{vol_status}）",
            "gap_pct": round(vol_ratio, 2),
        },
        {
            "id": "factor_weekly",
            "label": "周线下降趋势",
            "passed": weekly_down,
            "detail": f"周线趋势：{w_trend or '--'}",
            "gap_pct": None,
        },
        {
            "id": "not_strong_uptrend",
            "label": "4h 非上升趋势（硬过滤）",
            "passed": not_strong_up,
            "detail": f"当前 4h 结构：{base['trend4h']}（强上升趋势不逆势做空）",
            "gap_pct": None,
        },
    ]
    checklist = _strategy_checklist(
        analysis,
        checks,
        "多因子共振：价格结构/资金费率/量能/周线至少 "
        f"{COMBO_MIN_CONFLUENCE} 个维度同时确认才出单（三维共振理念）。",
        {
            "confluence": confluence,
            "confluence_names": confluence_names,
            "struct_weak": struct_weak,
            "funding_hot": funding_hot,
            "volume_shrunk": volume_shrunk,
            "weekly_down": weekly_down,
        },
    )

    if not not_strong_up:
        return _wait_payload(
            f"4h 处于上升趋势，即便 {confluence} 个因子共振也不逆势做空。",
            ["not_strong_uptrend"],
            checklist,
            mode,
        )
    if confluence < COMBO_MIN_CONFLUENCE:
        missing = [c["id"] for c in checks[:4] if not c["passed"]]
        return _wait_payload(
            f"仅 {confluence}/{4} 个因子共振（需 ≥ {COMBO_MIN_CONFLUENCE}），当前确认维度："
            f"{'、'.join(confluence_names) if confluence_names else '无'}。等待更多因子确认。",
            missing,
            checklist,
            mode,
        )

    # 共振确认后反抽挂空：入场区在现价上方，invalid 取压力位/30日高点上沿
    # 三维共振才加大仓位：共振越强风险比例越高，顶到 MAX_RISK_PCT 硬上限。
    risk_multiplier = COMBO_RISK_MULTIPLIERS.get(min(confluence, 4), 1.0)
    entry_low = price * 1.003
    entry_high = entry_low + max(atr * 0.5, price * 0.008)
    invalid_candidates = [entry_high * 1.012]
    if nearest_resistance:
        invalid_candidates.append(nearest_resistance * 1.004)
    if high30:
        invalid_candidates.append(high30 * 1.002)
    invalid_above = max(invalid_candidates)
    return _placeable_payload(
        "combo_confluence_short",
        (entry_low, entry_high),
        f"{confluence} 个因子共振（{'、'.join(confluence_names)}），风险比例 ×{risk_multiplier}，反抽区挂限价空。",
        invalid_above,
        checklist,
        mode,
        risk_multiplier=risk_multiplier,
    )
