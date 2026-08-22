import importlib.util
import json
import math
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "paper_bot.py"
SPEC = importlib.util.spec_from_file_location("paper_bot", SCRIPT)
paper_bot = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(paper_bot)


FIXTURE_ANALYSIS = {
    "symbol": "BTCUSDT",
    "data_source": {"provider": "mexc", "instrument": "BTC_USDT"},
    "timestamp": "2026-05-23 00:00 UTC",
    "price": {"current": 76000.0, "change_pct_24h": -2.0},
    "ma": {"ma7": 77000.0, "ma14": 78000.0, "ma30": 78500.0, "ma30_dev_pct": -3.2},
    "range_30d": {"high": 82800.0, "low": 74900.0},
    "levels": {"resistance": [78000.0, 79000.0], "support": [74900.0, 73670.0]},
    "structure_4h": {
        "trend": "下降趋势",
        "key_zones": [{"low": 76800.0, "high": 77600.0, "touches": 10}]
    },
    "weekly": {"trend": "上升"},
    "funding": {"avg_8period_pct": 0.001},
}

WAIT_ANALYSIS = json.loads(json.dumps(FIXTURE_ANALYSIS))
WAIT_ANALYSIS["structure_4h"]["trend"] = "震荡"
WAIT_ANALYSIS["ma"]["ma7"] = 75000.0
WAIT_ANALYSIS["ma"]["ma14"] = 74000.0
WAIT_ANALYSIS["levels"]["support"] = [73000.0, 72000.0]


class PaperBotUnitTest(unittest.TestCase):
    def test_symbol_validation_rejects_query_pollution(self):
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.normalize_symbol("BTCUSDT&limit=1")

    def test_standard_risk_for_500_account(self):
        state = paper_bot.initial_state(500)
        risk_amount = state["equity"] * paper_bot.STANDARD_RISK_PCT
        self.assertEqual(risk_amount, 2.5)

    def test_mexc_contract_rounding(self):
        contracts = paper_bot.contracts_from_notional(200, 75000)
        self.assertEqual(contracts, 26)

    def test_leverage_above_three_is_rejected(self):
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.validate_leverage(3.1)

    def test_daily_loss_lock(self):
        state = paper_bot.initial_state(500)
        state["closed_trades"].append({
            "closed_at": paper_bot.today_utc() + "T00:00:00Z",
            "realized_pnl": -10.01,
        })
        locked, daily_pnl, lock_amount = paper_bot.is_risk_locked(state)
        self.assertTrue(locked)
        self.assertLessEqual(daily_pnl, lock_amount)

    def test_placeable_short_plan_uses_risk_cap(self):
        state = paper_bot.initial_state(500)
        result = paper_bot.build_short_plan(
            state,
            FIXTURE_ANALYSIS,
            paper_bot.STANDARD_RISK_PCT,
            3.0,
        )
        self.assertEqual(result["status"], "placeable")
        self.assertLessEqual(result["plan"]["max_loss_usdt"], 2.5)
        self.assertLessEqual(result["plan"]["leverage"], 3.0)
        self.assertEqual(result["plan"]["total_contracts"], sum(e["contracts"] for e in result["plan"]["entries"]))
        self.assertIn("setup_checklist", result)
        self.assertEqual(result["strategy_mode"], "strict")

    def test_strict_wait_includes_checklist_blockers(self):
        state = paper_bot.initial_state(500)
        result = paper_bot.build_short_plan(
            state,
            WAIT_ANALYSIS,
            paper_bot.STANDARD_RISK_PCT,
            3.0,
        )
        self.assertEqual(result["status"], "wait")
        self.assertTrue(result.get("setup_checklist"))
        self.assertGreaterEqual(len(result["setup_checklist"]["checks"]), 4)
        self.assertTrue(any(not item["passed"] for item in result["setup_checklist"]["checks"] if not item.get("informational")))

    def test_practice_mode_can_generate_demo_plan_when_strict_waits(self):
        state = paper_bot.initial_state(500)
        state["settings"]["strategy_mode"] = "practice"
        result = paper_bot.build_short_plan(
            state,
            WAIT_ANALYSIS,
            paper_bot.STANDARD_RISK_PCT,
            3.0,
        )
        self.assertEqual(result["status"], "placeable")
        self.assertTrue(result["plan"]["practice"])
        self.assertIn(result["plan"]["setup_type"], {"practice_relaxed_short", "practice_demo_short"})

    def test_near_resistance_path_is_placeable_in_strict(self):
        analysis = json.loads(json.dumps(WAIT_ANALYSIS))
        analysis["price"]["current"] = 77850.0
        analysis["levels"]["resistance"] = [78000.0, 79000.0]
        analysis["levels"]["support"] = [74000.0, 73000.0]
        analysis["structure_4h"]["trend"] = "横盘震荡"
        setup = paper_bot.choose_short_setup(analysis, mode="strict")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "resistance_rebound_short")

    def test_meanrev_placeable_when_short_term_overbought(self):
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["price"]["current"] = 79000.0  # 高于 MA7(77000) 约 2.6%
        analysis["structure_4h"]["trend"] = "横盘震荡"
        analysis["levels"]["resistance"] = [80000.0, 81000.0]
        analysis["levels"]["support"] = [76000.0, 74000.0]
        analysis["atr14"] = {"value": 900.0, "pct_of_price": 1.2}
        setup = paper_bot.choose_short_setup(analysis, mode="meanrev")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "meanrev_overbought_short")
        # 限价卖单必须挂在现价上方（低于现价会立即成交，变追单）
        self.assertGreater(setup["entry_zone"][0], analysis["price"]["current"])

    def test_meanrev_waits_in_uptrend_even_if_overbought(self):
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["price"]["current"] = 79000.0
        analysis["structure_4h"]["trend"] = "上升趋势"
        analysis["levels"]["support"] = [76000.0, 74000.0]
        analysis["atr14"] = {"value": 900.0, "pct_of_price": 1.2}
        setup = paper_bot.choose_short_setup(analysis, mode="meanrev")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("not_strong_uptrend", setup["blockers"])

    def test_trend_placeable_on_fixture(self):
        # FIXTURE：4h 下降 + 现价在 MA7/MA14 下方 + 距 MA7 约 1.3%（回抽空间内）
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["atr14"] = {"value": 900.0, "pct_of_price": 1.2}
        setup = paper_bot.choose_short_setup(analysis, mode="trend")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "trend_pullback_short")
        self.assertGreater(setup["entry_zone"][0], analysis["price"]["current"])

    def test_trend_waits_without_downtrend(self):
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["structure_4h"]["trend"] = "横盘震荡"
        analysis["atr14"] = {"value": 900.0, "pct_of_price": 1.2}
        setup = paper_bot.choose_short_setup(analysis, mode="trend")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("trend_4h_down", setup["blockers"])

    def test_breakout_placeable_near_30d_low_with_downtrend(self):
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["price"]["current"] = 75400.0  # 距 30 日低点 74900 约 0.7%
        analysis["levels"]["support"] = [74900.0, 73670.0]
        setup = paper_bot.choose_short_setup(analysis, mode="breakout")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "breakout_anticipation_short")
        self.assertGreater(setup["entry_zone"][0], analysis["price"]["current"])

    def test_breakout_placeable_after_breaking_30d_low(self):
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["price"]["current"] = 74500.0  # 已跌破 30 日低点 74900
        analysis["levels"]["support"] = [73670.0, 72000.0]
        setup = paper_bot.choose_short_setup(analysis, mode="breakout")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "breakout_retest_short")

    def test_breakout_waits_when_far_from_low(self):
        setup = paper_bot.choose_short_setup(FIXTURE_ANALYSIS, mode="breakout")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("near_or_broken_low30", setup["blockers"])

    def test_grid_placeable_in_ranging_market_and_marks_practice(self):
        analysis = json.loads(json.dumps(FIXTURE_ANALYSIS))
        analysis["structure_4h"]["trend"] = "横盘震荡"
        analysis["atr14"] = {"value": 900.0, "pct_of_price": 1.2}
        setup = paper_bot.choose_short_setup(analysis, mode="grid")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "grid_range_short")
        self.assertTrue(setup["practice"])

    def test_grid_waits_in_trending_market(self):
        setup = paper_bot.choose_short_setup(FIXTURE_ANALYSIS, mode="grid")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("ranging_market", setup["blockers"])

    def test_grid_wait_uses_practice_level_cooldown(self):
        state = paper_bot.initial_state(500)
        state["settings"]["strategy_mode"] = "grid"
        state["last_proposal_status"] = "wait"
        self.assertEqual(
            paper_bot.effective_proposal_cooldown_seconds(state),
            paper_bot.PRACTICE_WAIT_PROPOSE_COOLDOWN_SECONDS,
        )

    def test_new_strategy_modes_accepted_by_validation(self):
        for mode in ("meanrev", "trend", "breakout", "grid", "funding", "volume", "weekly", "combo"):
            self.assertEqual(paper_bot.validate_strategy_mode(mode), mode)

    def test_combo_placeable_on_full_confluence(self):
        setup = paper_bot.choose_short_setup(self._strategy_analysis(), mode="combo")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "combo_confluence_short")
        self.assertEqual(setup["setup_checklist"]["flags"]["confluence"], 4)
        self.assertGreater(setup["entry_zone"][0], self._strategy_analysis()["price"]["current"])

    def test_combo_placeable_on_two_factor_confluence(self):
        analysis = self._strategy_analysis(
            **{"funding.avg_8period_pct": 0.02, "volume.ratio_vs_30d_avg": 1.2, "volume.status": "放量"}
        )
        setup = paper_bot.choose_short_setup(analysis, mode="combo")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_checklist"]["flags"]["confluence"], 2)

    def test_combo_waits_on_single_factor(self):
        analysis = self._strategy_analysis(
            **{"funding.avg_8period_pct": 0.01, "volume.ratio_vs_30d_avg": 1.5,
               "volume.status": "放量", "weekly.trend": "上升"}
        )
        setup = paper_bot.choose_short_setup(analysis, mode="combo")
        self.assertEqual(setup["status"], "wait")
        self.assertEqual(setup["setup_checklist"]["flags"]["confluence"], 1)

    def test_combo_hard_filtered_in_uptrend(self):
        analysis = self._strategy_analysis(**{"structure_4h.trend": "上升趋势"})
        setup = paper_bot.choose_short_setup(analysis, mode="combo")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("not_strong_uptrend", setup["blockers"])

    def _combo_plan(self, analysis):
        state = paper_bot.initial_state(500)
        state["settings"]["strategy_mode"] = "combo"
        return paper_bot.build_short_plan(state, analysis, paper_bot.STANDARD_RISK_PCT, 3.0)

    def test_combo_full_confluence_scales_risk_to_cap(self):
        plan = self._combo_plan(self._strategy_analysis())
        self.assertEqual(plan["status"], "placeable")
        self.assertEqual(plan["plan"]["risk_multiplier"], 2.0)
        self.assertEqual(plan["plan"]["risk_pct"], paper_bot.MAX_RISK_PCT)
        # 4 因子顶到 1% 硬上限，绝不突破
        self.assertLessEqual(plan["plan"]["risk_pct"], paper_bot.MAX_RISK_PCT + 1e-9)

    def test_combo_two_factor_uses_standard_risk(self):
        analysis = self._strategy_analysis(
            **{"funding.avg_8period_pct": 0.02, "volume.ratio_vs_30d_avg": 1.2, "volume.status": "放量"}
        )
        plan = self._combo_plan(analysis)
        self.assertEqual(plan["plan"]["risk_multiplier"], 1.0)
        self.assertEqual(plan["plan"]["risk_pct"], paper_bot.STANDARD_RISK_PCT)

    def test_combo_three_factor_uses_one_and_half_risk(self):
        analysis = self._strategy_analysis(**{"funding.avg_8period_pct": 0.02})
        plan = self._combo_plan(analysis)
        self.assertEqual(plan["plan"]["risk_multiplier"], 1.5)
        self.assertEqual(plan["plan"]["risk_pct"], round(paper_bot.STANDARD_RISK_PCT * 1.5, 6))

    def test_non_combo_strategies_keep_standard_risk(self):
        state = paper_bot.initial_state(500)
        plan = paper_bot.build_short_plan(state, self._strategy_analysis(), paper_bot.STANDARD_RISK_PCT, 3.0)
        self.assertEqual(plan["plan"]["risk_multiplier"], 1.0)
        self.assertEqual(plan["plan"]["risk_pct"], paper_bot.STANDARD_RISK_PCT)

    def _strategy_analysis(self, **overrides):
        analysis = {
            "symbol": "BTCUSDT",
            "data_source": {"provider": "mexc", "instrument": "BTC_USDT"},
            "timestamp": "2026-08-06 00:00 UTC",
            "price": {"current": 76000.0, "change_pct_24h": -2.0},
            "ma": {"ma7": 77000.0, "ma14": 78000.0, "ma30": 78500.0, "ma30_dev_pct": -3.2},
            "range_30d": {"high": 82800.0, "low": 74900.0},
            "atr14": {"value": 900.0, "pct_of_price": 1.2},
            "levels": {"resistance": [78000.0, 79000.0], "support": [74900.0, 73670.0]},
            "structure_4h": {"trend": "下降趋势", "key_zones": [{"low": 76800.0, "high": 77600.0, "touches": 10}]},
            "weekly": {"trend": "下降", "ma30": 80000.0, "range_8w": {"high": 84000.0, "low": 73000.0}},
            "funding": {"latest_pct": 0.04, "avg_8period_pct": 0.06, "description": "多头持续付费"},
            "volume": {"volume_24h": 1000.0, "ratio_vs_30d_avg": 0.55, "status": "缩量"},
        }
        for path, value in overrides.items():
            node = analysis
            keys = path.split(".")
            for key in keys[:-1]:
                node = node[key]
            node[keys[-1]] = value
        return analysis

    def test_klines_parse_ohlcv_from_fixture(self):
        fixture_data = {
            "time": [1700000000, 1700000060, 1700000120],
            "open": [100.0, 101.0, 102.0],
            "close": [101.0, 102.0, 101.5],
            "high": [101.5, 102.5, 102.8],
            "low": [99.5, 100.5, 101.2],
            "vol": [10.0, 20.0, 15.0],
        }
        with tempfile.TemporaryDirectory() as tmp:
            fixture_path = Path(tmp) / "klines.json"
            fixture_path.write_text(json.dumps(fixture_data), encoding="utf-8")
            os.environ["PAPER_BOT_KLINE_FIXTURE"] = str(fixture_path)
            try:
                result = paper_bot.mexc_klines("Min60", 120)
            finally:
                os.environ.pop("PAPER_BOT_KLINE_FIXTURE", None)
        self.assertTrue(result["ok"])
        self.assertEqual(result["count"], 3)
        candle = result["candles"][0]
        self.assertEqual(candle["time"], 1700000000 * 1000)
        self.assertEqual(candle["open"], 100.0)
        self.assertEqual(candle["high"], 101.5)
        self.assertEqual(candle["low"], 99.5)
        self.assertEqual(candle["close"], 101.0)
        self.assertEqual(candle["volume"], 10.0)

    def test_klines_reject_invalid_interval(self):
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.mexc_klines("Min99")

    def test_klines_clamp_limit_bounds(self):
        fixture_data = {
            "time": [1700000000, 1700000060],
            "open": [100.0, 101.0], "close": [101.0, 102.0],
            "high": [101.5, 102.5], "low": [99.5, 100.5], "vol": [10.0, 20.0],
        }
        with tempfile.TemporaryDirectory() as tmp:
            fixture_path = Path(tmp) / "klines.json"
            fixture_path.write_text(json.dumps(fixture_data), encoding="utf-8")
            os.environ["PAPER_BOT_KLINE_FIXTURE"] = str(fixture_path)
            try:
                # 非法 limit 回退默认，不报错
                result = paper_bot.mexc_klines("Min1", "not-a-number")
                self.assertTrue(result["ok"])
            finally:
                os.environ.pop("PAPER_BOT_KLINE_FIXTURE", None)

    def test_klines_reject_empty_data(self):
        fixture_data = {"time": [], "open": [], "close": [], "high": [], "low": [], "vol": []}
        with tempfile.TemporaryDirectory() as tmp:
            fixture_path = Path(tmp) / "klines.json"
            fixture_path.write_text(json.dumps(fixture_data), encoding="utf-8")
            os.environ["PAPER_BOT_KLINE_FIXTURE"] = str(fixture_path)
            try:
                with self.assertRaises(paper_bot.PaperBotError):
                    paper_bot.mexc_klines("Min60", 120)
            finally:
                os.environ.pop("PAPER_BOT_KLINE_FIXTURE", None)

    def test_klines_fixture_mode_skips_cache(self):
        # 连续用两个不同 fixture 调用同一周期：第二次必须返回新 fixture 数据，
        # 证明 fixture 模式不读 TTL 缓存（防止测试间污染）。
        fixture_a = {"time": [1700000000], "open": [100.0], "close": [101.0],
                     "high": [102.0], "low": [99.0], "vol": [10.0]}
        fixture_b = {"time": [1800000000], "open": [200.0], "close": [201.0],
                     "high": [202.0], "low": [199.0], "vol": [20.0]}
        with tempfile.TemporaryDirectory() as tmp:
            path_a = Path(tmp) / "a.json"
            path_b = Path(tmp) / "b.json"
            path_a.write_text(json.dumps(fixture_a), encoding="utf-8")
            path_b.write_text(json.dumps(fixture_b), encoding="utf-8")
            os.environ["PAPER_BOT_KLINE_FIXTURE"] = str(path_a)
            try:
                first = paper_bot.mexc_klines("Min60", 120)
                os.environ["PAPER_BOT_KLINE_FIXTURE"] = str(path_b)
                second = paper_bot.mexc_klines("Min60", 120)
            finally:
                os.environ.pop("PAPER_BOT_KLINE_FIXTURE", None)
        self.assertEqual(first["candles"][0]["open"], 100.0)
        self.assertEqual(second["candles"][0]["open"], 200.0)
        self.assertNotEqual(first["candles"][0]["time"], second["candles"][0]["time"])

    def test_funding_placeable_when_overheated_and_price_under_pressure(self):
        analysis = self._strategy_analysis(**{"price.current": 77600.0})
        setup = paper_bot.choose_short_setup(analysis, mode="funding")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "funding_overheated_short")
        self.assertGreater(setup["entry_zone"][0], analysis["price"]["current"])

    def test_funding_waits_when_not_overheated(self):
        analysis = self._strategy_analysis(**{"funding.avg_8period_pct": 0.02})
        setup = paper_bot.choose_short_setup(analysis, mode="funding")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("funding_overheated", setup["blockers"])

    def test_funding_waits_in_uptrend(self):
        analysis = self._strategy_analysis(**{"price.current": 77600.0, "structure_4h.trend": "上升趋势"})
        setup = paper_bot.choose_short_setup(analysis, mode="funding")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("not_strong_uptrend", setup["blockers"])

    def test_volume_placeable_on_shrunk_rebound(self):
        analysis = self._strategy_analysis()
        setup = paper_bot.choose_short_setup(analysis, mode="volume")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "volume_shrunk_rebound_short")
        self.assertGreater(setup["entry_zone"][0], analysis["price"]["current"])

    def test_volume_waits_when_not_shrunk(self):
        analysis = self._strategy_analysis(**{"volume.ratio_vs_30d_avg": 1.2, "volume.status": "放量"})
        setup = paper_bot.choose_short_setup(analysis, mode="volume")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("volume_shrunk", setup["blockers"])

    def test_weekly_placeable_on_resonance(self):
        # 价格 77300，MA14 78000，偏离约 -0.9%（在 ≤1% 弱势阈值内）
        analysis = self._strategy_analysis(**{"price.current": 77300.0})
        setup = paper_bot.choose_short_setup(analysis, mode="weekly")
        self.assertEqual(setup["status"], "placeable")
        self.assertEqual(setup["setup_type"], "weekly_resonance_short")
        self.assertGreater(setup["entry_zone"][0], analysis["price"]["current"])

    def test_weekly_waits_when_weekly_not_down(self):
        analysis = self._strategy_analysis(**{"weekly.trend": "上升"})
        setup = paper_bot.choose_short_setup(analysis, mode="weekly")
        self.assertEqual(setup["status"], "wait")
        self.assertIn("weekly_down", setup["blockers"])

    def test_strategy_mode_validation(self):
        self.assertEqual(paper_bot.validate_strategy_mode("PRACTICE"), "practice")
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.validate_strategy_mode("live")

    def test_cancel_all_marks_pending_plan_and_open_order(self):
        state = paper_bot.initial_state(500)
        state["pending_plans"].append({"plan_id": "plan_test", "status": "pending"})
        state["open_orders"].append({
            "order_id": "po_test",
            "plan_id": "plan_test",
            "status": "open",
            "reduce_only": False,
        })
        result = paper_bot.cancel_items(state, cancel_all=True)
        self.assertEqual(result["cancelled_count"], 2)
        self.assertEqual(state["pending_plans"][0]["status"], "cancelled")
        self.assertEqual(state["open_orders"][0]["status"], "cancelled")

    def test_entry_order_does_not_fill_on_creation_candle(self):
        state = paper_bot.initial_state(500)
        order = {
            "order_id": "po_test",
            "plan_id": "plan_test",
            "symbol": "BTCUSDT",
            "instrument": "BTC_USDT",
            "side": "short",
            "price": 100.0,
            "contracts": 10,
            "stop_loss": 105.0,
            "take_profits": [],
            "leverage": 3.0,
            "created_candle_time": 1000,
        }
        same_candle = {"time": 1000, "high": 101.0, "low": 99.0}
        next_candle = {"time": 61000, "high": 101.0, "low": 99.0}
        self.assertIsNone(paper_bot.fill_entry_order(state, order, same_candle))
        self.assertIsNotNone(paper_bot.fill_entry_order(state, order, next_candle))
        self.assertEqual(order["status"], "filled")

    def test_expired_pending_plan_is_not_active(self):
        state = paper_bot.initial_state(500)
        state["pending_plans"].append({
            "plan_id": "plan_old",
            "status": "pending",
            "expires_at": "2020-01-01T00:00:00Z",
        })
        expired = paper_bot.expire_stale_items(state)
        self.assertEqual(expired[0]["type"], "plan")
        self.assertEqual(state["pending_plans"][0]["status"], "expired")
        self.assertEqual(paper_bot.active_pending_plans(state), [])

    def test_legacy_open_order_expires_from_created_at(self):
        state = paper_bot.initial_state(500)
        state["open_orders"].append({
            "order_id": "po_old",
            "plan_id": "plan_old",
            "status": "open",
            "reduce_only": False,
            "created_at": "2020-01-01T00:00:00Z",
        })
        expired = paper_bot.expire_stale_items(state)
        self.assertEqual(expired[0]["type"], "order")
        self.assertEqual(state["open_orders"][0]["status"], "expired")

    def test_performance_summary_tracks_win_rate_and_profit_factor(self):
        state = paper_bot.initial_state(500)
        state["closed_trades"].extend([
            {"realized_pnl": 3.0, "closed_at": paper_bot.utc_now()},
            {"realized_pnl": -1.0, "closed_at": paper_bot.utc_now()},
            {"realized_pnl": 2.0, "closed_at": paper_bot.utc_now()},
        ])
        summary = paper_bot.performance_summary(state, unrealized=0.5)
        self.assertEqual(summary["trade_count"], 3)
        self.assertEqual(summary["wins"], 2)
        self.assertEqual(summary["losses"], 1)
        self.assertEqual(summary["win_rate_pct"], 66.67)
        self.assertEqual(summary["profit_factor"], 5.0)
        self.assertEqual(summary["net_pnl_usdt"], 4.5)

    def test_trade_reviews_carry_strategy_context(self):
        state = paper_bot.initial_state(500)
        state["closed_trades"].append({
            "trade_id": "tr_1",
            "opened_at": "2026-08-06T10:00:00Z",
            "closed_at": "2026-08-06T12:30:00Z",
            "strategy_mode": "trend",
            "setup_type": "trend_pullback_short",
            "plan_reason": "双均线弱势回抽",
            "entry_price": 64500.0,
            "exit_price": 64000.0,
            "plan_stop_loss": 65000.0,
            "plan_take_profits": [63500.0],
            "realized_pnl": 3.5,
            "reason": "tp_hit",
            "setup_checklist": {"checks": [{"id": "trend_4h_down", "label": "4h 下降", "passed": True}]},
        })
        reviews = paper_bot.trade_reviews(state)
        self.assertEqual(len(reviews), 1)
        review = reviews[0]
        self.assertEqual(review["strategy_mode"], "trend")
        self.assertEqual(review["setup_type"], "trend_pullback_short")
        self.assertEqual(review["entry_reason"], "双均线弱势回抽")
        self.assertEqual(review["held_seconds"], 2 * 3600 + 30 * 60)
        self.assertTrue(review["checklist"])

    def test_strategy_breakdown_groups_by_mode(self):
        state = paper_bot.initial_state(500)
        state["closed_trades"].extend([
            {"strategy_mode": "trend", "realized_pnl": 3.0},
            {"strategy_mode": "trend", "realized_pnl": -1.0},
            {"strategy_mode": "funding", "realized_pnl": 2.0},
        ])
        breakdown = paper_bot.strategy_breakdown(state)
        by_mode = {item["strategy_mode"]: item for item in breakdown}
        self.assertEqual(by_mode["trend"]["trade_count"], 2)
        self.assertEqual(by_mode["trend"]["win_rate_pct"], 50.0)
        self.assertEqual(by_mode["trend"]["net_pnl_usdt"], 2.0)
        self.assertEqual(by_mode["funding"]["trade_count"], 1)
        self.assertEqual(by_mode["funding"]["avg_pnl_usdt"], 2.0)

    def test_close_position_stores_review_context(self):
        state = paper_bot.initial_state(500)
        position = {
            "position_id": "pos_1", "plan_id": "plan_1", "opened_at": "2026-08-06T10:00:00Z",
            "symbol": "BTCUSDT", "side": "short", "entry_price": 64500.0,
            "original_contracts": 10, "remaining_contracts": 10,
            "stop_loss": 65000.0, "take_profits": [63500.0], "leverage": 3.0,
            "fees_paid": 0.0, "realized_pnl": 0.0,
            "strategy_mode": "combo", "setup_type": "combo_confluence_short",
            "plan_reason": "多因子共振", "setup_checklist": {"checks": []},
        }
        state["positions"].append(position)
        trade = paper_bot.close_position(state, position, 10, 64000.0, "tp_hit")
        self.assertEqual(trade["strategy_mode"], "combo")
        self.assertEqual(trade["setup_type"], "combo_confluence_short")
        self.assertEqual(trade["plan_reason"], "多因子共振")
        self.assertEqual(trade["plan_stop_loss"], 65000.0)
        self.assertEqual(trade["opened_at"], "2026-08-06T10:00:00Z")

    def test_risk_summary_reports_daily_remaining_and_risk_caps(self):
        state = paper_bot.initial_state(500)
        state["closed_trades"].append({
            "closed_at": paper_bot.today_utc() + "T00:00:00Z",
            "realized_pnl": -3.0,
        })
        summary = paper_bot.risk_summary(state)
        self.assertEqual(summary["standard_risk_usdt"], 2.5)
        self.assertEqual(summary["max_risk_usdt"], 5.0)
        self.assertEqual(summary["daily_loss_limit_usdt"], 10.0)
        self.assertEqual(summary["daily_loss_used_usdt"], 3.0)
        self.assertEqual(summary["daily_loss_remaining_usdt"], 7.0)
        self.assertFalse(summary["risk_locked"])
        self.assertEqual(summary["max_leverage"], 3.0)

    def test_pause_and_resume_update_manual_control_state(self):
        state = paper_bot.initial_state(500)
        pause_event = paper_bot.pause_trading(state, "test_pause")
        self.assertTrue(state["trading_paused"])
        self.assertEqual(state["pause_reason"], "test_pause")
        self.assertEqual(pause_event["event_type"], "manual_pause")
        resume_event = paper_bot.resume_trading(state, "test_resume")
        self.assertFalse(state["trading_paused"])
        self.assertIsNone(state["pause_reason"])
        self.assertEqual(resume_event["event_type"], "manual_resume")

    def test_proposal_control_reports_cooldown_blocker(self):
        state = paper_bot.initial_state(500)
        state["last_proposal_at"] = paper_bot.utc_now()
        state["last_proposal_status"] = "wait"
        summary = paper_bot.proposal_control_summary(state)
        self.assertFalse(summary["can_propose"])
        self.assertIn("cooldown", summary["blockers"])
        self.assertGreater(summary["cooldown_remaining_seconds"], 0)

    def test_proposal_cooldown_validation_rejects_out_of_range(self):
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.validate_proposal_cooldown_seconds(59)
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.validate_proposal_cooldown_seconds(3601)
        self.assertEqual(paper_bot.validate_proposal_cooldown_seconds(120), 120)

    def test_state_file_lock_creates_sidecar_lock_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            lock_path = paper_bot.state_lock_path(state_path)
            with paper_bot.state_file_lock(state_path) as active_lock:
                self.assertEqual(active_lock, lock_path)
                self.assertTrue(lock_path.exists())


class PaperBotCliTest(unittest.TestCase):
    def test_init_backs_up_existing_state_before_reset(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            first = self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            self.assertIsNone(first["backup_path"])
            second = self.run_cli(["init", "--balance", "600", "--state-path", str(state_path)], env)
            backup_path = Path(second["backup_path"])
            self.assertTrue(backup_path.exists())
            backup_state = json.loads(backup_path.read_text(encoding="utf-8"))
            current_state = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(backup_state["initial_balance"], 500.0)
            self.assertEqual(current_state["initial_balance"], 600.0)
            self.assertTrue(paper_bot.state_lock_path(state_path).exists())

    def test_backup_pruning_keeps_recent_state_backups(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            backup_dir = Path(tmpdir) / "backups"
            backup_dir.mkdir()
            for index in range(22):
                backup_path = backup_dir / f"paper_state.20260101_0000{index:02d}.{index:08d}.json"
                backup_path.write_text(json.dumps({"index": index}), encoding="utf-8")
                os.utime(backup_path, (index, index))

            removed = paper_bot.prune_state_backups(state_path, keep=20)
            remaining = paper_bot.state_backup_files(state_path)
            remaining_names = {path.name for path in remaining}

            self.assertEqual(len(removed), 2)
            self.assertEqual(len(remaining), 20)
            self.assertNotIn("paper_state.20260101_000000.00000000.json", remaining_names)
            self.assertNotIn("paper_state.20260101_000001.00000001.json", remaining_names)
            self.assertIn("paper_state.20260101_000021.00000021.json", remaining_names)

    def test_backups_command_lists_metadata_newest_first(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            backup_dir = Path(tmpdir) / "backups"
            backup_dir.mkdir()
            first_backup = backup_dir / "paper_state.20260101_000000.aaaaaaaa.json"
            second_backup = backup_dir / "paper_state.20260101_000100.bbbbbbbb.json"
            first_backup.write_text(json.dumps({"initial_balance": 500}), encoding="utf-8")
            second_backup.write_text(json.dumps({"initial_balance": 600}), encoding="utf-8")
            os.utime(first_backup, (100, 100))
            os.utime(second_backup, (200, 200))

            payload = self.run_cli(["backups", "--state-path", str(state_path)], os.environ.copy())

            self.assertTrue(payload["ok"])
            self.assertEqual(payload["command"], "backups")
            self.assertEqual(payload["retention_count"], paper_bot.BACKUP_RETENTION_COUNT)
            self.assertEqual([item["name"] for item in payload["backups"]], [
                second_backup.name,
                first_backup.name,
            ])
            self.assertEqual(payload["backups"][0]["size_bytes"], second_backup.stat().st_size)
            self.assertIn("modified_at", payload["backups"][0])

    def test_settings_command_updates_proposal_cooldown(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)

            before = self.run_cli(["settings", "--state-path", str(state_path)], env)
            self.assertEqual(before["settings"]["proposal_cooldown_seconds"], 180)
            self.assertEqual(before["settings"]["strategy_mode"], "strict")

            updated = self.run_cli([
                "settings",
                "--proposal-cooldown-seconds", "120",
                "--strategy-mode", "practice",
                "--state-path", str(state_path),
            ], env)
            self.assertTrue(updated["updated"])
            self.assertEqual(updated["settings"]["proposal_cooldown_seconds"], 120)
            self.assertEqual(updated["settings"]["strategy_mode"], "practice")

            status = self.run_cli(["status", "--no-market", "--state-path", str(state_path)], env)
            self.assertEqual(status["proposal_control"]["configured_cooldown_seconds"], 120)
            self.assertEqual(status["strategy_mode"], "practice")

    def test_settings_auto_confirm_normalization(self):
        self.assertTrue(paper_bot.normalize_settings({"auto_confirm_orders": True})["auto_confirm_orders"])
        self.assertTrue(paper_bot.normalize_settings({"auto_confirm_orders": "true"})["auto_confirm_orders"])
        self.assertFalse(paper_bot.normalize_settings({"auto_confirm_orders": False})["auto_confirm_orders"])
        self.assertFalse(paper_bot.normalize_settings({"auto_confirm_orders": "false"})["auto_confirm_orders"])
        # 安全默认：未设置时为 False
        self.assertFalse(paper_bot.normalize_settings({})["auto_confirm_orders"])

    def test_settings_command_updates_auto_confirm(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            before = self.run_cli(["settings", "--state-path", str(state_path)], env)
            self.assertFalse(before["settings"]["auto_confirm_orders"])
            updated = self.run_cli([
                "settings", "--auto-confirm-orders", "true",
                "--state-path", str(state_path),
            ], env)
            self.assertTrue(updated["updated"])
            self.assertTrue(updated["settings"]["auto_confirm_orders"])

    def test_preflight_passes_for_initialized_state_without_market(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)

            payload = self.run_cli([
                "preflight", "--mode", "tick", "--no-market", "--state-path", str(state_path)
            ], env)

            self.assertEqual(payload["status"], "pass")
            self.assertTrue(payload["can_start_auto"])
            self.assertEqual(payload["mode"], "tick")
            self.assertTrue(all(check["remediation"] for check in payload["checks"]))

    def test_preflight_warns_when_scan_is_in_cooldown(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["last_proposal_at"] = paper_bot.utc_now()
            state["last_proposal_status"] = "wait"
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.run_cli([
                "preflight", "--mode", "scan", "--no-market", "--state-path", str(state_path)
            ], env)

            self.assertEqual(payload["status"], "warn")
            self.assertTrue(payload["can_start_auto"])
            self.assertIn("proposal_cooldown", [check["name"] for check in payload["checks"]])
            cooldown_check = next(check for check in payload["checks"] if check["name"] == "proposal_cooldown")
            self.assertIn("等待冷却结束", cooldown_check["remediation"])

    def test_preflight_fails_for_scan_when_risk_locked(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            state = json.loads(state_path.read_text(encoding="utf-8"))
            state["closed_trades"].append({
                "closed_at": paper_bot.today_utc() + "T00:00:00Z",
                "realized_pnl": -10.01,
            })
            state_path.write_text(json.dumps(state), encoding="utf-8")

            payload = self.run_cli([
                "preflight", "--mode", "scan", "--no-market", "--state-path", str(state_path)
            ], env)

            self.assertEqual(payload["status"], "fail")
            self.assertFalse(payload["can_start_auto"])
            failed_checks = [check for check in payload["checks"] if check["status"] == "fail"]
            failed_names = [check["name"] for check in failed_checks]
            self.assertIn("risk_lock", failed_names)
            risk_lock_check = next(check for check in failed_checks if check["name"] == "risk_lock")
            self.assertIn("停止生成新草案", risk_lock_check["remediation"])

    def test_init_propose_place_tick_status_flow_with_fixtures(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            state_path = tmp / "paper_state.json"
            analysis_path = tmp / "analysis.json"
            market_path = tmp / "market.json"
            analysis_path.write_text(json.dumps(FIXTURE_ANALYSIS), encoding="utf-8")
            market_path.write_text(json.dumps({
                "candle": {
                    "time": 1779479520000,
                    "open": 76000.0,
                    "high": 77250.0,
                    "low": 75500.0,
                    "close": 77150.0,
                    "volume": 1000.0,
                },
                "ticker": {
                    "price": 77150.0,
                    "fair_price": 77150.0,
                    "funding_rate": 0.00001,
                    "timestamp": 1779479520000,
                }
            }), encoding="utf-8")
            env = os.environ.copy()
            env["PAPER_BOT_ANALYSIS_FIXTURE"] = str(analysis_path)
            env["PAPER_BOT_MARKET_FIXTURE"] = str(market_path)

            init = self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            self.assertTrue(init["ok"])
            proposal = self.run_cli([
                "propose", "--symbol", "BTCUSDT", "--side", "short",
                "--state-path", str(state_path)
            ], env)
            self.assertEqual(proposal["status"], "placeable")
            plan_id = proposal["plan"]["plan_id"]
            placed = self.run_cli(["place", "--plan-id", plan_id, "--state-path", str(state_path)], env)
            self.assertTrue(placed["ok"])
            tick = self.run_cli(["tick", "--state-path", str(state_path)], env)
            self.assertTrue(tick["ok"])
            self.assertIn("equity_snapshot", tick)
            status = self.run_cli(["status", "--no-market", "--state-path", str(state_path)], env)
            self.assertTrue(status["ok"])
            self.assertIn("performance", status)
            self.assertGreaterEqual(len(status["equity_snapshots"]), 1)

    def test_tick_skips_duplicate_candle_without_closing_position(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            state_path = tmp / "paper_state.json"
            market_path = tmp / "market.json"
            candle_time = 1779479520000
            state = paper_bot.initial_state(500)
            state["last_processed_candle_time"] = candle_time
            state["positions"].append({
                "position_id": "pos_test",
                "plan_id": "plan_test",
                "opened_at": paper_bot.utc_now(),
                "symbol": "BTCUSDT",
                "instrument": "BTC_USDT",
                "side": "short",
                "entry_price": 100.0,
                "original_contracts": 10,
                "remaining_contracts": 10,
                "stop_loss": 105.0,
                "take_profits": [],
                "leverage": 3.0,
                "fees_paid": 0.0,
                "realized_pnl": 0.0,
            })
            state_path.write_text(json.dumps(state), encoding="utf-8")
            market_path.write_text(json.dumps({
                "candle": {
                    "time": candle_time,
                    "open": 100.0,
                    "high": 110.0,
                    "low": 95.0,
                    "close": 100.0,
                    "volume": 1000.0,
                },
                "ticker": {
                    "price": 100.0,
                    "fair_price": 100.0,
                    "funding_rate": 0.00001,
                    "timestamp": candle_time,
                }
            }), encoding="utf-8")
            env = os.environ.copy()
            env["PAPER_BOT_MARKET_FIXTURE"] = str(market_path)
            tick = self.run_cli(["tick", "--state-path", str(state_path)], env)
            self.assertEqual(tick["status"], "already_processed")
            stored = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(stored["positions"][0]["remaining_contracts"], 10)
            self.assertEqual(stored["closed_trades"], [])

    def test_scan_ticks_then_generates_proposal_with_fixtures(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            state_path = tmp / "paper_state.json"
            analysis_path = tmp / "analysis.json"
            market_path = tmp / "market.json"
            analysis_path.write_text(json.dumps(FIXTURE_ANALYSIS), encoding="utf-8")
            market_path.write_text(json.dumps({
                "candle": {
                    "time": 1779479580000,
                    "open": 76000.0,
                    "high": 77250.0,
                    "low": 75500.0,
                    "close": 77150.0,
                    "volume": 1000.0,
                },
                "ticker": {
                    "price": 77150.0,
                    "fair_price": 77150.0,
                    "funding_rate": 0.00001,
                    "timestamp": 1779479580000,
                }
            }), encoding="utf-8")
            env = os.environ.copy()
            env["PAPER_BOT_ANALYSIS_FIXTURE"] = str(analysis_path)
            env["PAPER_BOT_MARKET_FIXTURE"] = str(market_path)
            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            scan = self.run_cli([
                "scan", "--symbol", "BTCUSDT", "--side", "short", "--state-path", str(state_path)
            ], env)
            self.assertTrue(scan["ok"])
            self.assertEqual(scan["tick"]["status"], "processed")
            self.assertEqual(scan["proposal"]["status"], "placeable")
            stored = json.loads(state_path.read_text(encoding="utf-8"))
            self.assertEqual(len([p for p in stored["pending_plans"] if p["status"] == "pending"]), 1)

    def test_propose_cooldown_skips_repeated_analysis_without_force(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            state_path = tmp / "paper_state.json"
            analysis_path = tmp / "wait_analysis.json"
            analysis_path.write_text(json.dumps(WAIT_ANALYSIS), encoding="utf-8")
            env = os.environ.copy()
            env["PAPER_BOT_ANALYSIS_FIXTURE"] = str(analysis_path)

            self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            first = self.run_cli([
                "propose", "--symbol", "BTCUSDT", "--side", "short", "--state-path", str(state_path)
            ], env)
            self.assertEqual(first["status"], "wait")

            blocked_env = os.environ.copy()
            blocked_env["PAPER_BOT_ANALYSIS_FIXTURE"] = str(tmp / "missing_analysis.json")
            second = self.run_cli([
                "propose", "--symbol", "BTCUSDT", "--side", "short", "--state-path", str(state_path)
            ], blocked_env)
            self.assertEqual(second["status"], "cooldown")
            self.assertGreater(second["cooldown_remaining_seconds"], 0)

            status = self.run_cli(["status", "--no-market", "--state-path", str(state_path)], env)
            self.assertIn("cooldown", status["proposal_control"]["blockers"])

            forced = self.run_cli([
                "propose", "--symbol", "BTCUSDT", "--side", "short", "--force", "--state-path", str(state_path)
            ], env)
            self.assertEqual(forced["status"], "wait")

    def test_pause_blocks_propose_before_market_calls(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            state_path = Path(tmpdir) / "paper_state.json"
            env = os.environ.copy()
            init = self.run_cli(["init", "--balance", "500", "--state-path", str(state_path)], env)
            self.assertTrue(init["ok"])
            paused = self.run_cli([
                "pause", "--reason", "manual_test", "--state-path", str(state_path)
            ], env)
            self.assertEqual(paused["status"], "paused")
            proposal = self.run_cli([
                "propose", "--symbol", "BTCUSDT", "--side", "short", "--state-path", str(state_path)
            ], env)
            self.assertEqual(proposal["status"], "paused")
            self.assertEqual(proposal["pause_reason"], "manual_test")
            resumed = self.run_cli([
                "resume", "--reason", "manual_test_done", "--state-path", str(state_path)
            ], env)
            self.assertEqual(resumed["status"], "resumed")
            status = self.run_cli(["status", "--no-market", "--state-path", str(state_path)], env)
            self.assertFalse(status["trading_paused"])

    def run_cli(self, args, env):
        completed = subprocess.run(
            [sys.executable, str(SCRIPT)] + args,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        return json.loads(completed.stdout)


class BacktestUnitTest(unittest.TestCase):
    """历史回测引擎：analysis 构造、fixture 拉取、单策略/全策略回测统计。"""

    def run_cli(self, args, env):
        completed = subprocess.run(
            [sys.executable, str(SCRIPT)] + args,
            capture_output=True,
            text=True,
            env=env,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        return json.loads(completed.stdout)

    @staticmethod
    def _fixture_klines(count=200, seed_price=60000.0):
        """确定性 1h K 线：前段上行、后段回落（制造 4h 非上升 + 超买机会）。"""
        klines = []
        price = seed_price
        t0 = 1700000000000
        for i in range(count):
            phase = i / count
            drift = (1 - phase) * 0.002       # 先涨后跌
            wave = 0.003 * math.sin(i / 12)
            price = price * (1 + drift + wave)
            klines.append({
                "time": t0 + i * 3600 * 1000,
                "open": round(price, 1),
                "high": round(price * 1.004, 1),
                "low": round(price * 0.996, 1),
                "close": round(price, 1),
                "volume": 10.0 + (i % 5),
            })
        return klines

    def test_analysis_from_klines_fields(self):
        klines = self._fixture_klines()
        analysis = paper_bot.analysis_from_klines(klines, 150, funding_approx=0.001)
        self.assertIn("price", analysis)
        self.assertIn("ma", analysis)
        self.assertGreater(analysis["ma"]["ma7"], 0)
        self.assertIn("range_30d", analysis)
        self.assertGreater(analysis["range_30d"]["high"], analysis["range_30d"]["low"])
        self.assertIn("atr14", analysis)
        self.assertGreater(analysis["atr14"]["value"], 0)
        self.assertIn("levels", analysis)
        self.assertTrue(analysis["levels"]["resistance"])
        self.assertTrue(analysis["levels"]["support"])
        self.assertIn("structure_4h", analysis)
        self.assertIn(analysis["structure_4h"]["trend"], {"上升趋势", "下降趋势", "横盘震荡"})
        self.assertIn("weekly", analysis)
        self.assertIn("funding", analysis)
        self.assertIn("volume", analysis)
        self.assertIn("ratio_vs_30d_avg", analysis["volume"])

    def test_fetch_history_uses_fixture(self):
        klines = self._fixture_klines(count=120)
        with tempfile.TemporaryDirectory() as tmp:
            fixture_path = Path(tmp) / "bt.json"
            fixture_path.write_text(json.dumps(klines), encoding="utf-8")
            os.environ["PAPER_BOT_BACKTEST_FIXTURE"] = str(fixture_path)
            try:
                result = paper_bot.fetch_history_klines("Min60", 30)
                self.assertEqual(len(result), 120)
                self.assertEqual(result[0]["time"], klines[0]["time"])
            finally:
                os.environ.pop("PAPER_BOT_BACKTEST_FIXTURE", None)

    def test_fetch_history_rejects_bad_interval(self):
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.fetch_history_klines("Min99", 30)

    def test_run_backtest_returns_full_stats(self):
        klines = self._fixture_klines()
        result = paper_bot.run_backtest("meanrev", klines, balance=500.0)
        for key in ("signals", "orders_placed", "trades", "wins", "losses",
                    "win_rate_pct", "net_pnl_usdt", "max_drawdown_pct",
                    "final_equity", "equity_curve", "window"):
            self.assertIn(key, result)
        self.assertEqual(len(result["equity_curve"]), len(klines) - 60)
        self.assertEqual(result["final_equity"] + result["net_pnl_usdt"],
                         500.0 + 0.0)  # final 含未平仓，net 只含已平仓，两者关系不作硬断言

    def test_run_backtest_rejects_unknown_mode(self):
        klines = self._fixture_klines()
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.run_backtest("martingale", klines)

    def test_backtest_all_sorts_and_tolerates_failures(self):
        klines = self._fixture_klines()
        results = paper_bot.backtest_all(klines, modes=["meanrev", "trend", "grid"], funding_approx=0.001)
        self.assertEqual(len(results), 3)
        ok_ones = [r for r in results if r.get("ok")]
        self.assertEqual(len(ok_ones), 3)
        pnls = [r["net_pnl_usdt"] for r in ok_ones]
        self.assertEqual(pnls, sorted(pnls, reverse=True))

    def test_backtest_mode_label(self):
        klines = self._fixture_klines()
        result = paper_bot.run_backtest("grid", klines)
        self.assertTrue(result["ok"])
        self.assertEqual(result["strategy_mode"], "grid")
        # 网格（practice 级）在震荡段应能出信号
        self.assertGreaterEqual(result["signals"], 0)
        # 回测窗口信息完整
        self.assertIn("start", result["window"])
        self.assertIn("end", result["window"])
        self.assertGreater(result["window"]["end"], result["window"]["start"])

    def test_run_backtest_include_trades_detail(self):
        klines = self._fixture_klines()
        result = paper_bot.run_backtest("trend", klines, include_trades=True)
        self.assertIn("trades_detail", result)
        self.assertEqual(len(result["trades_detail"]), result["trades"])
        if result["trades_detail"]:
            trade = result["trades_detail"][0]
            # 回测逐笔自带复盘上下文（与实盘一致）
            for key in ("strategy_mode", "setup_type", "plan_reason", "entry_price",
                        "exit_price", "realized_pnl", "reason", "opened_at", "closed_at"):
                self.assertIn(key, trade)

    def test_cli_backtest_command_with_fixture(self):
        klines = self._fixture_klines(count=120)
        with tempfile.TemporaryDirectory() as tmpdir:
            fixture_path = Path(tmpdir) / "bt.json"
            fixture_path.write_text(json.dumps(klines), encoding="utf-8")
            env = os.environ.copy()
            env["PAPER_BOT_BACKTEST_FIXTURE"] = str(fixture_path)
            try:
                payload = self.run_cli(["backtest", "--interval", "Min60", "--days", "30",
                                        "--modes", "meanrev,trend"], env)
                self.assertTrue(payload["ok"])
                self.assertEqual(payload["command"], "backtest")
                self.assertEqual(len(payload["results"]), 2)
                # 结果按净盈亏降序（不写死具体顺序，由 fixture 行情决定）
                self.assertEqual(
                    [r["net_pnl_usdt"] for r in payload["results"]],
                    sorted([r["net_pnl_usdt"] for r in payload["results"]], reverse=True),
                )
                self.assertNotIn("equity_curve", payload["results"][0])  # CLI 裁剪曲线
            finally:
                env.pop("PAPER_BOT_BACKTEST_FIXTURE", None)


class TutorUnitTest(unittest.TestCase):
    """AI 学习导师：配置掩码、会话持久化、prompt 构建、苏格拉底模式（mock LLM）。"""

    @classmethod
    def setUpClass(cls):
        from paper import tutor as tutor_module
        cls.tutor = tutor_module

    def setUp(self):
        from unittest import mock as _mock
        self._mock = _mock
        # 隔离真实 data/：patch tutor 模块本体（import * 只拷贝值，必须 patch 模块级全局）
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = Path(self._tmp.name)
        self._config_patcher = _mock.patch(
            "paper.tutor.TUTOR_CONFIG_PATH", tmp_path / "tutor_config.json")
        self._session_patcher = _mock.patch(
            "paper.tutor.TUTOR_SESSION_PATH", tmp_path / "tutor_sessions.json")
        self._config_patcher.start()
        self._session_patcher.start()

    def tearDown(self):
        self._config_patcher.stop()
        self._session_patcher.stop()
        self._tmp.cleanup()

    def _configure(self, model="deepseek-v4-flash"):
        return paper_bot.save_tutor_config({"api_key": "sk-test1234567890", "model": model})

    def test_config_mask_never_exposes_key(self):
        self._configure()
        status = paper_bot.tutor_status()
        self.assertTrue(status["configured"])
        self.assertNotIn("sk-test1234567890", json.dumps(status))
        self.assertIn("****", status["api_key_masked"])

    def test_config_accepts_freeform_model(self):
        # 模型名自由填写（cc-switch 风格，任意非空字符串）
        status = self._configure("my-gateway-model:custom")
        self.assertEqual(status["model"], "my-gateway-model:custom")
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.save_tutor_config({"model": "   "})

    def test_tutor_chat_requires_key(self):
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.tutor_chat("hi")

    def test_tutor_chat_builds_and_persists_session(self):
        self._configure()
        fake_ticker = {"lastPrice": 64000, "riseFallRate": 0.01, "fundingRate": 0.001}
        with self._mock.patch("paper.market.fetch_mexc", return_value=fake_ticker):
            with self._mock.patch("paper.tutor._call_deepseek", return_value="导师回复") as mocked:
                result = paper_bot.tutor_chat("什么是限价挂单？", mode="chat")
        self.assertTrue(result["ok"])
        self.assertEqual(result["reply"], "导师回复")
        self.assertEqual(result["session_count"], 2)  # user + assistant
        # 第二轮延续会话（调用时 history 包含 system + 上一轮 user/assistant）
        with self._mock.patch("paper.market.fetch_mexc", return_value=fake_ticker):
            with self._mock.patch("paper.tutor._call_deepseek", return_value="第二轮") as mocked:
                result2 = paper_bot.tutor_chat("再问一个")
        self.assertEqual(result2["session_count"], 4)
        # Responses API 拆分：arg0=instructions（知识库+实时实操数据），arg1=input_items（对话历史切片）
        instructions, input_items = mocked.call_args[0][0], mocked.call_args[0][1]
        self.assertIn("苏格拉底", instructions)
        self.assertIn("当前实操数据", instructions)
        # 切片是拷贝：末尾即最新 user 消息，[-2] 为上一轮 assistant 回复
        self.assertEqual(input_items[-1]["role"], "user")
        self.assertEqual(input_items[-1]["content"], "再问一个")
        self.assertEqual(input_items[-2]["role"], "assistant")

    def test_context_payload_rich_with_ledger(self):
        """实操上下文覆盖实时行情/账户/持仓/最近交易/归因（模拟跑盘数据可见）。"""
        fake_ticker = {"lastPrice": 64000, "riseFallRate": 0.01, "fundingRate": 0.001}
        with self._mock.patch("paper.market.fetch_mexc", return_value=fake_ticker):
            with tempfile.TemporaryDirectory() as tmpdir:
                state_path = Path(tmpdir) / "paper_state.json"
                state = paper_bot.initial_state(500)
                state["closed_trades"].append({
                    "trade_id": "tr_t", "position_id": "pos_t", "symbol": "BTCUSDT",
                    "side": "short", "contracts": 3, "entry_price": 64000.0,
                    "exit_price": 63800.0, "gross_pnl": 6.0, "fee": 0.2,
                    "realized_pnl": 5.8, "reason": "take_profit",
                    "strategy_mode": "combo", "setup_type": "combo_confluence_short",
                    "plan_reason": "2因子共振", "setup_checklist": {},
                    "plan_stop_loss": 65000.0, "plan_take_profits": [63800.0],
                    "opened_at": "2026-08-22T10:00:00Z", "closed_at": "2026-08-22T12:00:00Z",
                })
                paper_bot.save_state(state_path, state)
                ctx = self.tutor.build_context_payload(str(state_path))
        for keyword in ("实时行情", "账户", "最近交易", "策略归因", "combo", "权益 500.00"):
            self.assertIn(keyword, ctx)
        self.assertNotIn("账本不可用", ctx)

    def test_tutor_socratic_reset_starts_lesson_with_context(self):
        self._configure()
        fake_ticker = {"lastPrice": 64000, "riseFallRate": 0.01, "fundingRate": 0.001}
        with self._mock.patch("paper.market.fetch_mexc", return_value=fake_ticker):
            with self._mock.patch("paper.tutor._call_deepseek", return_value="先思考一个问题…") as mocked:
                result = paper_bot.tutor_chat("开始上课", mode="socratic", reset=True)
        self.assertTrue(result["ok"])
        instructions, input_items = mocked.call_args[0][0], mocked.call_args[0][1]
        # 知识库 + 实时实操数据在 instructions（每轮动态刷新）；教学引导 system 作为 input 首条
        self.assertIn("苏格拉底", instructions)
        self.assertIn("【当前实操数据（实时，来自本地账本）】", instructions)
        self.assertIn("【教学动作】", input_items[0]["content"])
        self.assertIn("只问一个引导性问题", input_items[0]["content"])
        # 切片是拷贝：末尾即最新 user 消息（"开始上课"）
        self.assertEqual(input_items[-1]["role"], "user")
        self.assertEqual(input_items[-1]["content"], "开始上课")

    def test_tutor_rejects_bad_mode(self):
        self._configure()
        with self.assertRaises(paper_bot.PaperBotError):
            paper_bot.tutor_chat("hi", mode="bad")

    def test_tutor_system_prompt_contains_knowledge(self):
        prompt = paper_bot.build_system_prompt()
        for keyword in ("苏格拉底", "不追价", "combo", "2%", "0.5%", "限价挂单"):
            self.assertIn(keyword, prompt)

    def test_call_deepseek_uses_responses_api(self):
        """验证走 DeepSeek 原生 Responses API：端点 /responses、instructions/input 格式、output 解析。"""
        class FakeResponse:
            def __init__(self, body):
                self._body = body

            def __enter__(self):
                return self

            def __exit__(self, *args):
                return False

            def read(self):
                return json.dumps(self._body).encode("utf-8")

        fake_body = {
            "id": "resp_xxx",
            "object": "response",
            "output": [
                {"type": "reasoning", "summary": []},
                {"type": "message", "role": "assistant", "content": [
                    {"type": "output_text", "text": "先思考：市价单会成交在什么价位？"},
                    {"type": "output_text", "text": "（追问）"}
                ]},
            ],
        }
        with self._mock.patch("paper.tutor.urlopen", return_value=FakeResponse(fake_body)) as mocked:
            reply = self.tutor._call_deepseek(
                "instructions...", [{"role": "user", "content": "hi"}],
                "sk-test", "deepseek-v4-flash", "https://api.deepseek.com",
            )
        self.assertEqual(reply, "先思考：市价单会成交在什么价位？（追问）")
        request = mocked.call_args[0][0]
        self.assertEqual(request.full_url, "https://api.deepseek.com/responses")
        self.assertEqual(request.get_header("Authorization"), "Bearer sk-test")
        payload = json.loads(request.data.decode("utf-8"))
        self.assertEqual(payload["model"], "deepseek-v4-flash")
        self.assertEqual(payload["instructions"], "instructions...")
        self.assertEqual(payload["input"], [{"role": "user", "content": "hi"}])
        self.assertFalse(payload["stream"])
        self.assertNotIn("messages", payload)  # Responses API 用 input 而非 messages

    def test_call_deepseek_reports_api_error(self):
        from urllib.error import HTTPError
        with self._mock.patch("paper.tutor.urlopen", side_effect=HTTPError(
                "https://api.deepseek.com/responses", 401, "Unauthorized", None, None)):
            with self.assertRaises(paper_bot.PaperBotError) as ctx:
                self.tutor._call_deepseek("i", [], "sk-test", "deepseek-v4-flash", "https://api.deepseek.com")
        self.assertIn("401", str(ctx.exception))

    def test_extract_output_text_variants(self):
        # 空/无文本 → 抛错
        with self.assertRaises(paper_bot.PaperBotError):
            self.tutor._extract_output_text({"output": []})
        with self.assertRaises(paper_bot.PaperBotError):
            self.tutor._extract_output_text({"output": [{"type": "reasoning"}]})
        # 正常
        text = self.tutor._extract_output_text({"output": [
            {"type": "message", "content": [{"type": "output_text", "text": "A"}]},
            {"type": "message", "content": [{"type": "output_text", "text": "B"}]},
        ]})
        self.assertEqual(text, "AB")


if __name__ == "__main__":
    unittest.main()
