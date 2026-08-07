"""命令行入口（argparse）。"""

import argparse
from .commands import command_backtest, command_backups, command_cancel, command_init, command_pause, command_place, command_propose, command_resume, command_scan, command_settings, command_status, command_tick
from .constants import DEFAULT_BALANCE, MAX_LEVERAGE, PaperBotError, STANDARD_RISK_PCT, STRATEGY_MODES, SUPPORTED_SYMBOL
from .preflight import command_preflight
from .state import state_file_lock, state_path_from_args
from .utils import error_exit, json_print


def build_parser():
    parser = argparse.ArgumentParser(description="BTC MEXC paper futures bot.")
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init")
    init_parser.add_argument("--balance", type=float, default=DEFAULT_BALANCE)
    init_parser.add_argument("--state-path")
    init_parser.set_defaults(func=command_init)

    backups_parser = subparsers.add_parser("backups")
    backups_parser.add_argument("--state-path")
    backups_parser.set_defaults(func=command_backups)

    settings_parser = subparsers.add_parser("settings")
    settings_parser.add_argument("--proposal-cooldown-seconds", type=int)
    settings_parser.add_argument("--strategy-mode", choices=sorted(STRATEGY_MODES))
    settings_parser.add_argument("--auto-confirm-orders", choices=["true", "false"])
    settings_parser.add_argument("--state-path")
    settings_parser.set_defaults(func=command_settings)

    preflight_parser = subparsers.add_parser("preflight")
    preflight_parser.add_argument("--mode", default="tick", choices=["tick", "scan"])
    preflight_parser.add_argument("--no-market", action="store_true")
    preflight_parser.add_argument("--state-path")
    preflight_parser.set_defaults(func=command_preflight)

    propose_parser = subparsers.add_parser("propose")
    propose_parser.add_argument("--symbol", required=True)
    propose_parser.add_argument("--side", required=True, choices=["short"])
    propose_parser.add_argument("--risk-pct", type=float, default=STANDARD_RISK_PCT)
    propose_parser.add_argument("--leverage", type=float, default=MAX_LEVERAGE)
    propose_parser.add_argument("--force", action="store_true")
    propose_parser.add_argument("--state-path")
    propose_parser.set_defaults(func=command_propose)

    place_parser = subparsers.add_parser("place")
    place_parser.add_argument("--plan-id", required=True)
    place_parser.add_argument("--state-path")
    place_parser.set_defaults(func=command_place)

    pause_parser = subparsers.add_parser("pause")
    pause_parser.add_argument("--reason", default="manual_pause")
    pause_parser.add_argument("--state-path")
    pause_parser.set_defaults(func=command_pause)

    resume_parser = subparsers.add_parser("resume")
    resume_parser.add_argument("--reason", default="manual_resume")
    resume_parser.add_argument("--state-path")
    resume_parser.set_defaults(func=command_resume)

    cancel_parser = subparsers.add_parser("cancel")
    cancel_parser.add_argument("--all", action="store_true")
    cancel_parser.add_argument("--plan-id")
    cancel_parser.add_argument("--order-id")
    cancel_parser.add_argument("--state-path")
    cancel_parser.set_defaults(func=command_cancel)

    tick_parser = subparsers.add_parser("tick")
    tick_parser.add_argument("--state-path")
    tick_parser.set_defaults(func=command_tick)

    scan_parser = subparsers.add_parser("scan")
    scan_parser.add_argument("--symbol", default=SUPPORTED_SYMBOL)
    scan_parser.add_argument("--side", default="short", choices=["short"])
    scan_parser.add_argument("--risk-pct", type=float, default=STANDARD_RISK_PCT)
    scan_parser.add_argument("--leverage", type=float, default=MAX_LEVERAGE)
    scan_parser.add_argument("--force", action="store_true")
    scan_parser.add_argument("--state-path")
    scan_parser.set_defaults(func=command_scan)

    status_parser = subparsers.add_parser("status")
    status_parser.add_argument("--state-path")
    status_parser.add_argument("--no-market", action="store_true")
    status_parser.set_defaults(func=command_status)

    backtest_parser = subparsers.add_parser("backtest")
    backtest_parser.add_argument("--interval", default="Min60",
                                 choices=["Min1", "Min5", "Min15", "Min30", "Min60", "Hour4", "Day1", "Week1"])
    backtest_parser.add_argument("--days", type=int, default=30)
    backtest_parser.add_argument("--modes", help="逗号分隔的策略子集，如 combo,meanrev（默认全部）")
    backtest_parser.add_argument("--balance", type=float, default=DEFAULT_BALANCE)
    backtest_parser.add_argument("--risk-pct", type=float, default=STANDARD_RISK_PCT)
    backtest_parser.add_argument("--leverage", type=float, default=MAX_LEVERAGE)
    backtest_parser.set_defaults(func=command_backtest)
    return parser

def main():
    parser = build_parser()
    args = parser.parse_args()
    try:
        path = state_path_from_args(args)
        with state_file_lock(path):
            payload = args.func(args)
    except PaperBotError as exc:
        error_exit(str(exc))
    json_print(payload)
