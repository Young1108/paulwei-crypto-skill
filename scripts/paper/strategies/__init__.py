"""策略注册与分发。

10 个策略模式按职责拆到子模块：
- classic：strict / practice（价格结构综合判断）
- price：meanrev / trend / breakout / grid（价格、均线、区间结构驱动）
- factors：funding / volume / weekly（资金费率、量能、周线独立因子）
- combo：多因子共振（≥2 维度确认 + 共振强度联动仓位）
"""

from ..utils import validate_strategy_mode
from ..constants import DEFAULT_STRATEGY_MODE
from .classic import _setup_classic
from .price import _setup_meanrev, _setup_trend, _setup_breakout, _setup_grid
from .factors import _setup_funding, _setup_volume, _setup_weekly
from .combo import _setup_combo

_SETUP_DISPATCH = {
    "meanrev": _setup_meanrev,
    "trend": _setup_trend,
    "breakout": _setup_breakout,
    "grid": _setup_grid,
    "funding": _setup_funding,
    "volume": _setup_volume,
    "weekly": _setup_weekly,
    "combo": _setup_combo,
}


def choose_short_setup(analysis, mode=DEFAULT_STRATEGY_MODE):
    """按策略模式分发到对应的 setup 评估函数。"""
    mode = validate_strategy_mode(mode)
    if mode in ("strict", "practice"):
        return _setup_classic(analysis, mode)
    return _SETUP_DISPATCH[mode](analysis, mode)
