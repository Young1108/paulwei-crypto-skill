# 策略双模式与魏神做空标定

更新日期：2026-07-15

## 1. 双模式

| 模式 | 用途 | 出单条件 |
|------|------|----------|
| `strict`（默认） | 贴近魏神风格，宁可观望 | 破位回抽 / 双均线弱势 / 4h 下降 / 靠近压力且非上升 |
| `practice` | 只练「确认→挂单→成交」流程 | 单均线弱势或更宽压力区；仍不足则生成**演示**限价空单（标注 practice） |

切换方式：

- 网页顶部「策略模式」单选
- CLI：`python3 scripts/paper_bot.py settings --strategy-mode practice`

硬过滤两边共用：贴着支撑且 4h 非下降 → **禁止追空**。

## 2. 观望原因卡片

`evaluate_short_checklist()` 在每次 `propose/scan` 后写入 `last_setup_checklist`，前端「做空条件检查」展示：

- 不在支撑附近追空
- 跌破关键支撑（差多少 %）
- 4h 下降趋势
- 价格在 MA7+MA14 下方（上方偏离 %）
- 接近压力区 ≤2%
- MA30 背景（仅参考）

观望时原因文案会附带「还差：…」。

## 3. 实盘标定（BTC-Trading-Since-2020）

脚本：`scripts/calibrate_short_setup.py`  
输出：`references/calibration_short_setup.json`

基于 `api-v1-execution-tradeHistory.csv` 中 **51,187** 笔卖出成交（滚动均线就绪后）：

| 指标 | 结果 |
|------|------|
| 同时低于 MA7+MA14 | **42.75%** |
| 在 24h 高点 2% 以内 | **55.42%** |
| 中位距 24h 高点 | **1.60%** |
| MA7 中位偏离 | ≈ **0%** |

### 对规则的影响

1. **双均线弱势不能当唯一门槛**（历史只有约 43% 卖出满足）。
2. **strict 增加**「靠近压力区 ≤2% 且 4h 非上升」→ `resistance_rebound_short`。
3. **practice** 用更宽 2.5% 压力区 / 单均线，必要时演示单。

重跑标定：

```bash
python3 scripts/calibrate_short_setup.py
# 或
python3 scripts/calibrate_short_setup.py --data-dir /path/to/BTC-Trading-Since-2020
```
