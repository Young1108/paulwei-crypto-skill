"""行情获取：MEXC 公共行情、多周期 K 线、analyze.py 调用。"""

from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import Request, urlopen
import json
import os
import subprocess
import sys
import threading
import time
from .constants import ANALYZE_SCRIPT, MARKET_STALE_SECONDS, MEXC_API_BASE, MEXC_SYMBOL, PaperBotError
from .utils import epoch_ms


def market_age_seconds(market):
    if not market:
        return None
    timestamp = market.get("timestamp")
    if not timestamp:
        return None
    try:
        value = int(float(timestamp))
    except (TypeError, ValueError):
        return None
    if value <= 0:
        return None
    if value < 1_000_000_000_000:
        value *= 1000
    return round(max(0, epoch_ms() - value) / 1000, 1)

def market_status(market):
    if not market:
        return "unavailable"
    age = market_age_seconds(market)
    if age is None:
        return "unknown"
    return "live" if age <= MARKET_STALE_SECONDS else "stale"

def http_get_json(url, timeout=4.0):
    req = Request(url, headers={"User-Agent": "paulwei-paper-bot/1.0"})
    try:
        with urlopen(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except HTTPError as exc:
        body = exc.read().decode("utf-8", errors="replace")
        raise PaperBotError(f"MEXC HTTP error {exc.code}: {body}") from exc
    except URLError as exc:
        raise PaperBotError(f"MEXC network error: {exc.reason}") from exc
    except json.JSONDecodeError as exc:
        raise PaperBotError("MEXC returned non-JSON response.") from exc

def fetch_mexc(endpoint, **params):
    query = urlencode(params)
    url = f"{MEXC_API_BASE}/{endpoint}?{query}" if query else f"{MEXC_API_BASE}/{endpoint}"
    payload = http_get_json(url)
    if not isinstance(payload, dict) or payload.get("success") is not True:
        raise PaperBotError(f"MEXC API error for {endpoint}: {payload}")
    return payload.get("data")

def latest_mexc_candle():
    fixture = os.environ.get("PAPER_BOT_MARKET_FIXTURE")
    if fixture:
        with Path(fixture).open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if "candle" in payload:
            return payload["candle"]

    data = fetch_mexc(f"contract/kline/{MEXC_SYMBOL}", interval="Min1", limit=1)
    required = ["time", "open", "close", "high", "low", "vol"]
    if not isinstance(data, dict) or any(key not in data for key in required):
        raise PaperBotError("MEXC candle response is malformed.")
    if not data["time"]:
        raise PaperBotError("MEXC candle response is empty.")
    return {
        "time": int(data["time"][-1]) * 1000,
        "open": float(data["open"][-1]),
        "close": float(data["close"][-1]),
        "high": float(data["high"][-1]),
        "low": float(data["low"][-1]),
        "volume": float(data["vol"][-1])
    }

KLINE_INTERVALS = {"Min1", "Min5", "Min15", "Min30", "Min60", "Hour4", "Day1", "Week1"}

# K 线 TTL 缓存：同一周期 15 秒内直接命中，切换周期/自动刷新不再重复请求 MEXC。
KLINE_CACHE_TTL_SECONDS = 15
_kline_cache = {}
_kline_cache_lock = threading.Lock()

def mexc_klines(interval="Min60", limit=120, ttl_seconds=KLINE_CACHE_TTL_SECONDS):
    """拉取多周期 K 线供前端蜡烛图渲染。返回 OHLCV 数组，时间升序。

    带 TTL 内存缓存（fixture 模式跳过，避免测试间污染）。
    """
    interval = str(interval or "Min60")
    if interval not in KLINE_INTERVALS:
        raise PaperBotError(f"interval must be one of {sorted(KLINE_INTERVALS)}.")
    try:
        limit = int(limit)
    except (TypeError, ValueError):
        limit = 120
    limit = max(2, min(limit, 500))
    fixture = os.environ.get("PAPER_BOT_KLINE_FIXTURE")
    cache_key = f"{interval}:{limit}"
    if not fixture and ttl_seconds > 0:
        now = time.time()
        with _kline_cache_lock:
            cached = _kline_cache.get(cache_key)
            if cached and now - cached[0] < ttl_seconds:
                return cached[1]
    if fixture:
        with Path(fixture).open("r", encoding="utf-8") as handle:
            data = json.load(handle)
    else:
        data = fetch_mexc(f"contract/kline/{MEXC_SYMBOL}", interval=interval, limit=limit)
    required = ["time", "open", "close", "high", "low", "vol"]
    if not isinstance(data, dict) or any(key not in data for key in required):
        raise PaperBotError("MEXC kline response is malformed.")
    times = data["time"]
    candles = []
    for index in range(len(times)):
        candles.append({
            "time": int(times[index]) * 1000,
            "open": float(data["open"][index]),
            "high": float(data["high"][index]),
            "low": float(data["low"][index]),
            "close": float(data["close"][index]),
            "volume": float(data["vol"][index]),
        })
    if not candles:
        raise PaperBotError("MEXC kline response is empty.")
    result = {
        "ok": True,
        "symbol": MEXC_SYMBOL,
        "interval": interval,
        "count": len(candles),
        "candles": candles,
    }
    if not fixture and ttl_seconds > 0:
        with _kline_cache_lock:
            _kline_cache[cache_key] = (time.time(), result)
    return result

def latest_mexc_ticker():
    fixture = os.environ.get("PAPER_BOT_MARKET_FIXTURE")
    if fixture:
        with Path(fixture).open("r", encoding="utf-8") as handle:
            payload = json.load(handle)
        if "ticker" in payload:
            return payload["ticker"]

    data = fetch_mexc("contract/ticker", symbol=MEXC_SYMBOL)
    if not isinstance(data, dict):
        raise PaperBotError("MEXC ticker response is malformed.")
    return {

        "price": float(data["lastPrice"]),
        "fair_price": float(data.get("fairPrice", data["lastPrice"])),
        "funding_rate": float(data.get("fundingRate", 0)),
        "timestamp": int(data.get("timestamp", 0)),
        "change_pct_24h": float(data.get("riseFallRate", 0)) * 100,
        "high_24h": float(data.get("high24Price", 0) or 0),
        "low_24h": float(data.get("lower24Price", 0) or 0),
        "bid": float(data.get("bid1", 0) or 0),
        "ask": float(data.get("ask1", 0) or 0),
        "volume_24h": float(data.get("volume24", 0) or 0)
    }

def run_analyze(symbol):
    fixture = os.environ.get("PAPER_BOT_ANALYSIS_FIXTURE")
    if fixture:
        with Path(fixture).open("r", encoding="utf-8") as handle:
            return json.load(handle)

    env = os.environ.copy()
    env["PAULWEI_MARKET_PROVIDERS"] = "mexc"
    env.setdefault("PAULWEI_MARKET_REQUEST_TIMEOUT", "2.5")
    env.setdefault("PAULWEI_MARKET_ROUTE_TIMEOUT", "4.5")
    completed = subprocess.run(
        [sys.executable, str(ANALYZE_SCRIPT), symbol],
        capture_output=True,
        text=True,
        timeout=8,
        env=env,
        check=False
    )
    try:
        payload = json.loads(completed.stdout)
    except json.JSONDecodeError as exc:
        raise PaperBotError(f"analyze.py returned invalid JSON: {completed.stderr}") from exc
    if completed.returncode != 0 or "error" in payload:
        raise PaperBotError(payload.get("error", "analyze.py failed."))
    return payload
