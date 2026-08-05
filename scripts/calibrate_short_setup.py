#!/usr/bin/env python3
"""
用魏神开源实盘成交标定 paper 做空过滤条件。

默认读取同级 workspace 的 BTC-Trading-Since-2020，
输出 JSON 到 references/calibration_short_setup.json。

用法：
  python3 scripts/calibrate_short_setup.py
  python3 scripts/calibrate_short_setup.py --data-dir /path/to/BTC-Trading-Since-2020
"""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import deque
from datetime import datetime, timezone
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
DEFAULT_DATA_DIR = ROOT.parent / "BTC-Trading-Since-2020"
DEFAULT_OUTPUT = ROOT / "references" / "calibration_short_setup.json"


def parse_ts(value: str) -> datetime:
    text = str(value).replace("Z", "+00:00")
    return datetime.fromisoformat(text)


def percentile(values, q: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(round((len(ordered) - 1) * q))))
    return float(ordered[index])


def calibrate(data_dir: Path) -> dict:
    exec_path = data_dir / "api-v1-execution-tradeHistory.csv"
    if not exec_path.exists():
        raise FileNotFoundError(f"missing trade history: {exec_path}")

    rows = []
    with exec_path.open(newline="", encoding="utf-8") as handle:
        for row in csv.DictReader(handle):
            if row.get("execType") != "Trade":
                continue
            symbol = row.get("symbol") or ""
            if not symbol.startswith("XBT"):
                continue
            try:
                price = float(row.get("lastPx") or 0)
                ts = parse_ts(row.get("transactTime") or row.get("timestamp"))
                side = row.get("side")
            except (TypeError, ValueError):
                continue
            if price <= 0 or side not in {"Buy", "Sell"}:
                continue
            rows.append((ts, price, side))
    rows.sort(key=lambda item: item[0])

    window_7: deque = deque()
    window_14: deque = deque()
    window_30: deque = deque()
    window_24: deque = deque()
    sum7 = sum14 = sum30 = 0.0

    def push(window, total, ts, price, days):
        window.append((ts, price))
        total += price
        cutoff = ts.timestamp() - days * 86400
        while window and window[0][0].timestamp() < cutoff:
            _, old = window.popleft()
            total -= old
        return total

    stats = {
        "sell_trades": 0,
        "below_ma7": 0,
        "below_ma14": 0,
        "below_both": 0,
        "above_ma7": 0,
        "above_ma30": 0,
        "near_24h_high_2pct": 0,
        "dev_ma7": [],
        "dev_ma14": [],
        "dev_ma30": [],
        "dist_to_24h_high_pct": [],
    }

    for ts, price, side in rows:
        if side == "Sell" and len(window_7) >= 20 and window_14 and window_30 and window_24:
            ma7 = sum7 / len(window_7)
            ma14 = sum14 / len(window_14)
            ma30 = sum30 / len(window_30)
            high24 = max(item[1] for item in window_24)
            stats["sell_trades"] += 1
            stats["dev_ma7"].append((price - ma7) / ma7 * 100)
            stats["dev_ma14"].append((price - ma14) / ma14 * 100)
            stats["dev_ma30"].append((price - ma30) / ma30 * 100)
            if price < ma7:
                stats["below_ma7"] += 1
            else:
                stats["above_ma7"] += 1
            if price < ma14:
                stats["below_ma14"] += 1
            if price < ma7 and price < ma14:
                stats["below_both"] += 1
            if price > ma30:
                stats["above_ma30"] += 1
            dist_high = (high24 - price) / high24 * 100
            stats["dist_to_24h_high_pct"].append(dist_high)
            if dist_high <= 2.0:
                stats["near_24h_high_2pct"] += 1

        sum7 = push(window_7, sum7, ts, price, 7)
        sum14 = push(window_14, sum14, ts, price, 14)
        sum30 = push(window_30, sum30, ts, price, 30)
        window_24.append((ts, price))
        cutoff = ts.timestamp() - 86400
        while window_24 and window_24[0][0].timestamp() < cutoff:
            window_24.popleft()

    n = stats["sell_trades"] or 1

    def rate(count):
        return round(100.0 * count / n, 2)

    payload = {
        "source": str(exec_path),
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "trade_rows": len(rows),
        "checked_sell_trades": stats["sell_trades"],
        "rates_pct": {
            "below_ma7": rate(stats["below_ma7"]),
            "below_ma14": rate(stats["below_ma14"]),
            "below_ma7_and_ma14": rate(stats["below_both"]),
            "above_ma7": rate(stats["above_ma7"]),
            "above_ma30": rate(stats["above_ma30"]),
            "within_2pct_of_24h_high": rate(stats["near_24h_high_2pct"]),
        },
        "median_pct": {
            "dev_ma7": round(statistics.median(stats["dev_ma7"]), 3) if stats["dev_ma7"] else None,
            "dev_ma14": round(statistics.median(stats["dev_ma14"]), 3) if stats["dev_ma14"] else None,
            "dev_ma30": round(statistics.median(stats["dev_ma30"]), 3) if stats["dev_ma30"] else None,
            "dist_to_24h_high": (
                round(statistics.median(stats["dist_to_24h_high_pct"]), 3)
                if stats["dist_to_24h_high_pct"]
                else None
            ),
        },
        "percentiles_pct": {
            "dev_ma30_p25": round(percentile(stats["dev_ma30"], 0.25), 3),
            "dev_ma30_p75": round(percentile(stats["dev_ma30"], 0.75), 3),
            "dist_to_24h_high_p25": round(percentile(stats["dist_to_24h_high_pct"], 0.25), 3),
            "dist_to_24h_high_p75": round(percentile(stats["dist_to_24h_high_pct"], 0.75), 3),
        },
        "implications_for_paper_bot": {
            "strict": [
                "保留破位回抽、双均线弱势、4h 下降趋势路径。",
                "新增：靠近压力区(≤2%)且非上升趋势可生成反弹做空，对齐历史约 55% 高位附近卖出。",
                "双均线弱势不是历史必要条件（仅约 43%），因此不可作为唯一门槛。",
            ],
            "practice": [
                "单均线弱势或更宽压力区(≤2.5%)即可出单。",
                "条件仍不足时生成演示限价空单，仅用于走完确认/成交练习。",
            ],
        },
    }
    return payload


def main():
    parser = argparse.ArgumentParser(description="Calibrate short setup from Paul Wei trade history.")
    parser.add_argument("--data-dir", default=str(DEFAULT_DATA_DIR))
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    args = parser.parse_args()
    data_dir = Path(args.data_dir).expanduser().resolve()
    output = Path(args.output).expanduser().resolve()
    payload = calibrate(data_dir)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({"ok": True, "output": str(output), "checked_sell_trades": payload["checked_sell_trades"]}, ensure_ascii=False))


if __name__ == "__main__":
    main()
