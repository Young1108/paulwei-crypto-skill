"""账本状态管理：加载/保存/迁移/初始化 + 备份。"""

from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import fcntl
import json
import os
import shutil
import uuid
from .constants import BACKUP_RETENTION_COUNT, DEFAULT_AUTO_CONFIRM_ORDERS, DEFAULT_STATE_PATH, DEFAULT_STRATEGY_MODE, PROPOSE_COOLDOWN_SECONDS, PaperBotError
from .utils import utc_now, validate_proposal_cooldown_seconds, validate_strategy_mode


def state_path_from_args(args):
    raw_path = getattr(args, "state_path", None) or os.environ.get("PAPER_BOT_STATE_PATH")
    return Path(raw_path).expanduser().resolve() if raw_path else DEFAULT_STATE_PATH

def state_lock_path(path):
    return path.with_suffix(path.suffix + ".lock")

@contextmanager
def state_file_lock(path):
    lock_path = state_lock_path(path)
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    with lock_path.open("a", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            yield lock_path
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

def default_settings():
    return {
        "proposal_cooldown_seconds": PROPOSE_COOLDOWN_SECONDS,
        "strategy_mode": DEFAULT_STRATEGY_MODE,
        "auto_confirm_orders": DEFAULT_AUTO_CONFIRM_ORDERS,
    }

def normalize_settings(raw_settings):
    settings = default_settings()
    if isinstance(raw_settings, dict):
        settings.update(raw_settings)
    try:
        settings["proposal_cooldown_seconds"] = validate_proposal_cooldown_seconds(
            settings.get("proposal_cooldown_seconds")
        )
    except PaperBotError:
        settings["proposal_cooldown_seconds"] = PROPOSE_COOLDOWN_SECONDS
    try:
        settings["strategy_mode"] = validate_strategy_mode(settings.get("strategy_mode"))
    except PaperBotError:
        settings["strategy_mode"] = DEFAULT_STRATEGY_MODE
    # 布尔设置：接受 JSON 布尔；字符串 "false"/"0"/"no" 也按 False 处理。
    raw_confirm = settings.get("auto_confirm_orders")
    if isinstance(raw_confirm, str):
        settings["auto_confirm_orders"] = raw_confirm.strip().lower() in {"1", "true", "yes", "on"}
    else:
        settings["auto_confirm_orders"] = bool(raw_confirm)
    return settings

def state_settings(state):
    settings = normalize_settings(state.get("settings", {}))
    state["settings"] = settings
    return settings

def load_state(path):
    if not path.exists():
        raise PaperBotError("Paper state not initialized. Run init first.")
    with path.open("r", encoding="utf-8") as handle:
        return migrate_state(json.load(handle))

def save_state(path, state):
    path.parent.mkdir(parents=True, exist_ok=True)
    state["updated_at"] = utc_now()
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with tmp_path.open("w", encoding="utf-8") as handle:
        json.dump(state, handle, ensure_ascii=False, indent=2, sort_keys=False)
        handle.write("\n")
    tmp_path.replace(path)

def backup_state_file(path):
    if not path.exists():
        return None
    backup_dir = path.parent / "backups"
    backup_dir.mkdir(parents=True, exist_ok=True)
    timestamp = utc_now().replace("-", "").replace(":", "").replace("T", "_").replace("Z", "")
    backup_path = backup_dir / f"{path.stem}.{timestamp}.{uuid.uuid4().hex[:8]}{path.suffix}"
    shutil.copy2(path, backup_path)
    prune_state_backups(path)
    return backup_path

def state_backup_files(path):
    backup_dir = path.parent / "backups"
    if not backup_dir.exists():
        return []
    pattern = f"{path.stem}.*{path.suffix}"
    return sorted(
        backup_dir.glob(pattern),
        key=lambda item: (item.stat().st_mtime, item.name),
        reverse=True,
    )

def prune_state_backups(path, keep=BACKUP_RETENTION_COUNT):
    keep_count = max(1, int(keep))
    backup_files = state_backup_files(path)
    removed = []
    for backup_file in backup_files[keep_count:]:
        try:
            backup_file.unlink()
            removed.append(str(backup_file))
        except FileNotFoundError:
            continue
    return removed

def backup_metadata(path):
    backups = []
    for backup_file in state_backup_files(path):
        try:
            stat = backup_file.stat()
        except FileNotFoundError:
            continue
        backups.append({
            "name": backup_file.name,
            "path": str(backup_file),
            "size_bytes": stat.st_size,
            "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        })
    return backups

def initial_state(balance):
    now = utc_now()
    return {
        "version": 1,
        "mode": "paper",
        "exchange": "mexc",
        "symbol_scope": ["BTCUSDT"],
        "created_at": now,
        "updated_at": now,
        "initial_balance": round(float(balance), 4),
        "cash_balance": round(float(balance), 4),
        "equity": round(float(balance), 4),
        "peak_equity": round(float(balance), 4),
        "max_drawdown_pct": 0.0,
        "positions": [],
        "open_orders": [],
        "pending_plans": [],
        "closed_trades": [],
        "risk_events": [],
        "funding_snapshots": [],
        "equity_snapshots": [],
        "settings": default_settings(),
        "last_tick_at": None,
        "last_candle_time": None,
        "last_processed_candle_time": None,
        "last_market_timestamp": None,
        "trading_paused": False,
        "pause_reason": None,
        "paused_at": None,
        "resumed_at": None,
        "last_proposal_at": None,
        "last_proposal_status": None,
        "last_proposal_reason": None,
        "last_setup_checklist": None,
        "last_action": "initialized"
    }

def migrate_state(state):
    state.setdefault("version", 1)
    state.setdefault("positions", [])
    state.setdefault("open_orders", [])
    state.setdefault("pending_plans", [])
    state.setdefault("closed_trades", [])
    state.setdefault("risk_events", [])
    state.setdefault("funding_snapshots", [])
    state.setdefault("equity_snapshots", [])
    state_settings(state)
    state.setdefault("last_setup_checklist", None)
    state.setdefault("last_tick_at", None)
    state.setdefault("last_candle_time", None)
    state.setdefault("last_processed_candle_time", None)
    state.setdefault("last_market_timestamp", None)
    state.setdefault("trading_paused", False)
    state.setdefault("pause_reason", None)
    state.setdefault("paused_at", None)
    state.setdefault("resumed_at", None)
    state.setdefault("last_proposal_at", None)
    state.setdefault("last_proposal_status", None)
    state.setdefault("last_proposal_reason", None)
    state.setdefault("last_action", None)
    return state
