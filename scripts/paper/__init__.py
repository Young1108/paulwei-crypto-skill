"""paper 交易引擎包。

把原单体 paper_bot.py 按职责拆分为分层模块：

- constants   常量配置与 PaperBotError
- utils       时间/格式化/校验/数学 helper
- state       账本状态管理与备份
- control     风控与交易控制（冷却/暂停/取消/日损锁定）
- market      行情获取（MEXC 公共行情、多周期 K 线、analyze 调用）
- checklist   做空条件结构化评估
- strategies  10 个策略模式（classic/price/factors/combo 子包）
- plan        交易计划构建（分档、止损止盈、仓位）
- execution   撮合与持仓执行（成交、止盈止损、权益快照）
- reporting   绩效与状态报表
- backtest    历史回测引擎（K 线分页拉取 + 复用生产撮合逻辑）
- tutor       AI 学习导师（DeepSeek 苏格拉底式教学）
- preflight   运行前自检
- commands    CLI 子命令
- cli         命令行入口

本 __init__ 聚合导出公共 API，保持与历史 `import paper_bot` 的兼容。
"""

from .constants import *
from .utils import *
from .state import *
from .control import *
from .market import *
from .checklist import *
from .strategies import choose_short_setup
from .plan import *
from .execution import *
from .reporting import *
from .backtest import *
from .tutor import *
from .preflight import *
from .commands import *
from .cli import build_parser, main
