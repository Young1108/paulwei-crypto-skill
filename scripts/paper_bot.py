#!/usr/bin/env python3
"""BTC Paper 合约机器人（兼容门面）。

实现已按软件工程脚手架拆分到 ``paper/`` 包：
本文件仅保留命令行入口与历史 ``import paper_bot`` 路径的兼容，
所有公共符号都从 ``paper`` 包 re-export。

CLI 用法不变：
    python3 scripts/paper_bot.py init --balance 500
    python3 scripts/paper_bot.py scan --symbol BTCUSDT --side short
    ...
"""

import sys
from pathlib import Path

# 保证从任意位置 import/运行本文件时都能定位到 paper 包。
sys.path.insert(0, str(Path(__file__).resolve().parent))

from paper import *  # noqa: F401,F403  -- 兼容历史 paper_bot.* 的符号访问
from paper.cli import build_parser, main  # noqa: F401


if __name__ == "__main__":
    main()
