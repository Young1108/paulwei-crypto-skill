"""策略公共构件：checklist 组装与 placeable/wait payload。"""

from ..checklist import evaluate_short_checklist
from ..utils import round_price


def _strategy_checklist(analysis, checks, note, extra_flags=None):
    """用策略专属 checks 组装 checklist，结构保持与 strict 版一致，前端零改动。"""
    base = evaluate_short_checklist(analysis)
    flags = dict(base["flags"])
    if extra_flags:
        flags.update(extra_flags)
    return {
        "price": base["price"],
        "trend4h": base["trend4h"],
        "nearest_support": base["nearest_support"],
        "nearest_resistance": base["nearest_resistance"],
        "flags": flags,
        "checks": checks,
        "passed_count": sum(1 for c in checks if c["passed"] and not c.get("informational")),
        "total_count": sum(1 for c in checks if not c.get("informational")),
        "calibration_note": note,
    }

def _wait_payload(reason, blockers, checklist, mode):
    return {
        "status": "wait",
        "reason": reason,
        "price": checklist["price"],
        "nearest_support": checklist["nearest_support"],
        "strategy_mode": mode,
        "setup_checklist": checklist,
        "blockers": blockers,
    }

def _placeable_payload(setup_type, entry_zone, reason, invalid_above, checklist, mode, practice=False, risk_multiplier=1.0):
    return {
        "status": "placeable",
        "setup_type": setup_type,
        "entry_zone": [round_price(entry_zone[0], "up"), round_price(entry_zone[1], "up")],
        "reason": reason,
        "invalid_above": round_price(invalid_above, "up"),
        "strategy_mode": mode,
        "practice": practice,
        "risk_multiplier": risk_multiplier,
        "setup_checklist": checklist,
    }
