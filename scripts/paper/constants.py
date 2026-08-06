"""常量配置与异常定义。"""

from pathlib import Path
import re


# scripts/paper/constants.py -> 上溯两级到项目根（原 paper_bot.py 在 scripts/ 下用 parents[1]）。
ROOT_DIR = Path(__file__).resolve().parents[2]

DEFAULT_STATE_PATH = ROOT_DIR / "data" / "paper_state.json"

ANALYZE_SCRIPT = ROOT_DIR / "scripts" / "analyze.py"

MEXC_API_BASE = "https://contract.mexc.com/api/v1"

SUPPORTED_SYMBOL = "BTCUSDT"

MEXC_SYMBOL = "BTC_USDT"

SYMBOL_RE = re.compile(r"^[A-Z0-9]{2,20}USDT$")

CONTRACT_SIZE_BTC = 0.0001

MIN_VOL = 1

VOL_UNIT = 1

PRICE_UNIT = 0.1

MAKER_FEE_RATE = 0.0

TAKER_FEE_RATE = 0.0001

DEFAULT_BALANCE = 500.0

STANDARD_RISK_PCT = 0.005

MAX_RISK_PCT = 0.01

MAX_LEVERAGE = 3.0

DAILY_LOSS_LOCK_PCT = 0.02

PLAN_EXPIRY_SECONDS = 4 * 60 * 60

CANDLE_INTERVAL_MS = 60 * 1000

MARKET_STALE_SECONDS = 30

BACKUP_RETENTION_COUNT = 20

PROPOSE_COOLDOWN_SECONDS = 3 * 60

WAIT_PROPOSE_COOLDOWN_SECONDS = 10

PRACTICE_WAIT_PROPOSE_COOLDOWN_SECONDS = 0

MIN_PROPOSE_COOLDOWN_SECONDS = 60

MAX_PROPOSE_COOLDOWN_SECONDS = 60 * 60

# 自动运行是否自动确认挂单（安全默认关闭）：开启后 scan 出单即自动 place，
# 机器人进入全自动闭环；关闭则仍只生成待确认草案。
DEFAULT_AUTO_CONFIRM_ORDERS = False

STRATEGY_MODES = {"strict", "practice", "meanrev", "trend", "breakout", "grid", "funding", "volume", "weekly", "combo"}

DEFAULT_STRATEGY_MODE = "strict"

STRATEGY_MODE_LABELS = {
    "strict": "严格模式",
    "practice": "练习模式",
    "meanrev": "均值回归",
    "trend": "趋势跟随",
    "breakout": "突破做空",
    "grid": "做空网格",
    "funding": "资金费率偏向",
    "volume": "缩量反弹空",
    "weekly": "周线共振空",
    "combo": "多因子共振",
}

PRACTICE_LIKE_MODES = {"practice", "grid"}

MEANREV_MA7_DEV_PCT = 2.0

MEANREV_MA30_DEV_PCT = 8.0

TREND_PULLBACK_MAX_PCT = 1.5

BREAKOUT_PROXIMITY_PCT = 1.0

GRID_MIN_RANGE_PCT = 4.0

FUNDING_OVERHEAT_AVG_PCT = 0.05

FUNDING_OVERHEAT_LATEST_PCT = 0.03

VOLUME_SHRINK_RATIO = 0.7

WEEKLY_DAILY_WEAK_MAX_MA14_DEV_PCT = 1.0

COMBO_MIN_CONFLUENCE = 2

COMBO_RISK_MULTIPLIERS = {2: 1.0, 3: 1.5, 4: 2.0}

CALIBRATION_NEAR_HIGH_PCT = 0.02

CALIBRATION_PRACTICE_NEAR_RESISTANCE_PCT = 0.025

CALIBRATION_PRACTICE_SINGLE_MA_OK = True

class PaperBotError(Exception):
    """Paper 机器人可预期错误。"""
