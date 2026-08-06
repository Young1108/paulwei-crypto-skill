"""通用工具：时间、格式化、校验、数学 helper。"""

from datetime import datetime, timezone
import json
import math
import sys
import time
from .constants import CANDLE_INTERVAL_MS, CONTRACT_SIZE_BTC, DEFAULT_STRATEGY_MODE, MAX_LEVERAGE, MAX_PROPOSE_COOLDOWN_SECONDS, MIN_PROPOSE_COOLDOWN_SECONDS, MIN_VOL, PRICE_UNIT, PaperBotError, STRATEGY_MODES, SUPPORTED_SYMBOL, SYMBOL_RE, VOL_UNIT


def utc_now():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")

def epoch_ms():
    return int(time.time() * 1000)

def current_candle_time_ms(now_ms=None):
    value = now_ms if now_ms is not None else epoch_ms()
    return (int(value) // CANDLE_INTERVAL_MS) * CANDLE_INTERVAL_MS

def parse_utc_ms(value):
    if not value:
        return None
    try:
        text = str(value)
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        parsed = datetime.fromisoformat(text)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=timezone.utc)
        return int(parsed.timestamp() * 1000)
    except ValueError:
        return None

def today_utc():
    return datetime.now(timezone.utc).strftime("%Y-%m-%d")

def json_print(payload):
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=False))

def error_exit(message, code=1):
    json_print({"ok": False, "error": message})
    sys.exit(code)

def normalize_symbol(raw_symbol):
    symbol = raw_symbol.strip().upper()
    if not SYMBOL_RE.fullmatch(symbol):
        raise PaperBotError(
            "Invalid symbol format. Use BTCUSDT only for paper v1; "
            "query strings or special characters are rejected."
        )
    if symbol != SUPPORTED_SYMBOL:
        raise PaperBotError("Paper v1 only supports BTCUSDT / MEXC BTC_USDT.")
    return symbol

def round_price(price, mode="nearest"):
    units = price / PRICE_UNIT
    if mode == "up":
        return round(math.ceil(units) * PRICE_UNIT, 1)
    if mode == "down":
        return round(math.floor(units) * PRICE_UNIT, 1)
    return round(round(units) * PRICE_UNIT, 1)

def round_contracts(raw_contracts):
    contracts = math.floor(raw_contracts / VOL_UNIT) * VOL_UNIT
    return int(contracts) if contracts >= MIN_VOL else 0

def contracts_from_notional(notional_usdt, price):
    return round_contracts(notional_usdt / (price * CONTRACT_SIZE_BTC))

def notional_from_contracts(contracts, price):
    return contracts * CONTRACT_SIZE_BTC * price

def validate_leverage(leverage):
    if leverage <= 0:
        raise PaperBotError("leverage must be positive.")
    if leverage > MAX_LEVERAGE:
        raise PaperBotError(f"Paper v1 leverage cap is {MAX_LEVERAGE}x.")

def validate_proposal_cooldown_seconds(value):
    try:
        seconds = int(value)
    except (TypeError, ValueError) as exc:
        raise PaperBotError("proposal cooldown seconds must be an integer.") from exc
    if seconds < MIN_PROPOSE_COOLDOWN_SECONDS:
        raise PaperBotError(
            f"proposal cooldown seconds must be >= {MIN_PROPOSE_COOLDOWN_SECONDS}."
        )
    if seconds > MAX_PROPOSE_COOLDOWN_SECONDS:
        raise PaperBotError(
            f"proposal cooldown seconds must be <= {MAX_PROPOSE_COOLDOWN_SECONDS}."
        )
    return seconds

def validate_strategy_mode(value):
    mode = str(value or DEFAULT_STRATEGY_MODE).strip().lower()
    if mode not in STRATEGY_MODES:
        raise PaperBotError("strategy mode must be strict or practice.")
    return mode

def short_psych_price(target, ending):
    base = math.floor(target / 1000) * 1000 + ending
    while base < target:
        base += 1000
    return round_price(base, "up")

def _pct_gap(price, reference, above=True):
    if not reference or price <= 0:
        return None
    if above:
        return round((reference - price) / price * 100, 3)
    return round((price - reference) / price * 100, 3)
