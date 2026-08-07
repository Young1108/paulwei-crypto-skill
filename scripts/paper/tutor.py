"""AI 学习导师：DeepSeek 驱动的交易教学（参考 Deeptutor 的苏格拉底式教学法）。

设计原则：
- **零第三方依赖**：DeepSeek API 是 OpenAI 兼容的纯 HTTP JSON，用 urllib 直调。
- **本地化**：API Key 存 `data/tutor_config.json`（gitignore，不入库）；会话历史存
  `data/tutor_sessions.json`；响应一律掩码 Key。
- **苏格拉底式教学**（参考 Deeptutor）：导师优先反问引导用户自己思考，评估回答后
  再追问/纠正/总结，而不是直接给答案。
- **个性化**：每次对话注入用户当前实操数据（行情/持仓/最近交易/策略归因/回测排行），
  让导师基于真实数据教学。
"""

import json
import os
import uuid
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

from .constants import ROOT_DIR, PaperBotError

TUTOR_CONFIG_PATH = ROOT_DIR / "data" / "tutor_config.json"
TUTOR_SESSION_PATH = ROOT_DIR / "data" / "tutor_sessions.json"
DEEPSEEK_API_BASE = "https://api.deepseek.com"
# DeepSeek 原生 Responses API（OpenAI Responses 格式，官方文档：
# https://api-docs.deepseek.com/guides/responses_api）。端点为 base_url + /responses。
RESPONSES_PATH = "/responses"
DEFAULT_MODEL = "deepseek-v4-flash"   # Responses API 当前唯一支持模型（v4-pro 8 月初加入）
MAX_HISTORY_MESSAGES = 40          # 会话保留最近 N 条（防 token 膨胀）
REQUEST_TIMEOUT_SECONDS = 60
MAX_RESPONSE_CHARS = 12000
MAX_OUTPUT_TOKENS = 2000

# 教学模式
MODE_CHAT = "chat"                 # 自由问答指导
MODE_SOCRATIC = "socratic"         # 苏格拉底反问教学


# ---------------------------------------------------------------------------
# 配置管理（本地存储，Key 掩码）
# ---------------------------------------------------------------------------

def load_tutor_config():
    """读取导师配置；文件不存在时返回默认。"""
    default = {"api_key": "", "base_url": DEEPSEEK_API_BASE, "model": DEFAULT_MODEL}
    if not TUTOR_CONFIG_PATH.exists():
        return default
    try:
        with TUTOR_CONFIG_PATH.open("r", encoding="utf-8") as handle:
            raw = json.load(handle)
    except (OSError, ValueError):
        return default
    return {
        "api_key": str(raw.get("api_key") or ""),
        "base_url": str(raw.get("base_url") or DEEPSEEK_API_BASE).rstrip("/"),
        "model": str(raw.get("model") or DEFAULT_MODEL),
    }


def save_tutor_config(raw_config):
    """保存导师配置（校验 model/base_url，api_key 可为空=未配置）。返回配置状态。"""
    config = load_tutor_config()
    if raw_config is None:
        raise PaperBotError("config payload required.")
    if isinstance(raw_config.get("api_key"), str) and raw_config["api_key"]:
        config["api_key"] = raw_config["api_key"].strip()
    if isinstance(raw_config.get("base_url"), str) and raw_config["base_url"].strip():
        config["base_url"] = raw_config["base_url"].strip().rstrip("/")
    model = raw_config.get("model")
    if model:
        model = str(model).strip()
        if not model:
            raise PaperBotError("model must not be empty.")
        config["model"] = model   # 模型名自由填写（兼容自定义/网关模型名，如 cc-switch 风格）
    TUTOR_CONFIG_PATH.parent.mkdir(parents=True, exist_ok=True)
    with TUTOR_CONFIG_PATH.open("w", encoding="utf-8") as handle:
        json.dump(config, handle, ensure_ascii=False, indent=2)
    return tutor_status()


def mask_api_key(api_key):
    """掩码 Key：sk-****abcd（只留后 4 位）。"""
    if not api_key:
        return ""
    if len(api_key) <= 8:
        return "*" * len(api_key)
    return f"{api_key[:3]}****{api_key[-4:]}"


def tutor_status():
    """导师配置状态（供前端展示，永不返回完整 Key）。"""
    config = load_tutor_config()
    return {
        "ok": True,
        "configured": bool(config["api_key"]),
        "api_key_masked": mask_api_key(config["api_key"]),
        "model": config["model"],
        "base_url": config["base_url"],
        "session_count": len(_load_session()),
    }


# ---------------------------------------------------------------------------
# 会话持久化
# ---------------------------------------------------------------------------

def _load_session():
    if not TUTOR_SESSION_PATH.exists():
        return []
    try:
        with TUTOR_SESSION_PATH.open("r", encoding="utf-8") as handle:
            messages = json.load(handle)
    except (OSError, ValueError):
        return []
    return messages if isinstance(messages, list) else []


def _save_session(messages):
    TUTOR_SESSION_PATH.parent.mkdir(parents=True, exist_ok=True)
    trimmed = messages[-MAX_HISTORY_MESSAGES:]
    with TUTOR_SESSION_PATH.open("w", encoding="utf-8") as handle:
        json.dump(trimmed, handle, ensure_ascii=False, indent=2)


def clear_session():
    """清空学习会话。"""
    if TUTOR_SESSION_PATH.exists():
        TUTOR_SESSION_PATH.unlink()
    return {"ok": True, "cleared": True}


# ---------------------------------------------------------------------------
# 知识库 system prompt（苏格拉底教学法 + 项目知识）
# ---------------------------------------------------------------------------

def build_system_prompt():
    return """你是「魏神交易导师」，基于 Paul Wei 的交易哲学和本模拟交易系统，指导用户学习 BTC 做空交易。

【教学原则 · 苏格拉底式（Socratic，参考 DeepTutor）】
- 核心方式是**反问引导**：先让用户自己说出思考，而不是直接给答案。
- 一次只聚焦**一个知识点**，提出的问题要具体、有思考空间，不要一次抛一堆。
- 用户回答后：
  - 答对了 → 明确肯定 + 用一句话深化，再推进到下一层。
  - 答错了 → 指出关键误区（不贴整段正确答案），给一个脚手架提示，再问一次。
  - 卡住/不知道 → 给一个例子或类比帮助思考，鼓励继续，不直接泄题。
- 当用户通过回答证明理解了核心概念后，才给出完整的权威解释与总结。
- 全程中文；回答简洁（通常 2-5 句），不要长篇大论。

【知识库 · 本系统核心概念】
- Paul Wei 哲学：不追价（建仓全部限价挂单，等价格来，建仓中位耗时 3.5 小时）；
  小仓位（单笔标准风险 0.5%）；接受低胜率（方向段胜率仅 26.3%）靠高盈亏比
  （利润因子 6.87）盈利；三维共振（方向/结构/资金费率同时出现）才加大仓位；
  分批出场（动能减弱即减仓）。
- 10 个策略：strict/practice（价格结构综合判断）、meanrev（MA7 偏离≥+2% 超买回归）、
  trend（双均线下方+4h 下降，回抽 MA7 挂空）、breakout（海龟式：临近/跌破 30 日低点）、
  grid（4h 震荡+区间≥4%，分批挂空）、funding（费率均值≥+0.05% 过热）、
  volume（量比<0.7 缩量反弹）、weekly（周线下降+日线弱势共振）、
  combo（价格结构/费率/量能/周线 ≥2 维共振；仓位随共振 0.5%→0.75%→1.0% 硬上限）。
- 风控：限价挂单价必须 ≥ 现价（否则立即成交=追单）；杠杆 ≤3x；单笔风险 ≤1%；
  日内亏损 2% 锁定停止出单；草案 4 小时未确认过期；K 线幂等撮合不重复成交。
- 复盘：每笔交易带策略上下文快照（形态/理由/checklist），可归因哪个策略在赚钱；
  策略实验室=实时独立账户对比；策略回测=历史 K 线检验（胜率/盈亏比/回撤）。

【个性化】
- 用户实操数据会以 <当前实操数据> 注入，点评时要结合这些真实数据（如某策略回测
  垫底、某笔交易违反了什么原则）。
- 教学优先结合用户自己的交易与回测结果举例，让学习落地。
"""


def build_context_payload(state_path=None):
    """从账本 + 回测缓存拼装当前实操数据（供个性化教学）。"""
    parts = []
    state = None
    if state_path:
        try:
            from .state import load_state
            state = load_state(Path(state_path))
        except PaperBotError:
            state = None
    if state:
        market = state.get("last_market_timestamp") and "已获取" or "未获取"
        settings = state.get("settings", {})
        parts.append(
            f"- 策略模式: {settings.get('strategy_mode', 'strict')} | "
            f"自动确认挂单: {'开' if settings.get('auto_confirm_orders') else '关'}"
        )
        parts.append(f"- 权益: {state.get('equity', 0)} U | 持仓: {len(state.get('positions', []))} | "
                     f"挂单: {len(state.get('open_orders', []))}")
        trades = state.get("closed_trades", [])
        if trades:
            recent = trades[-3:]
            parts.append("- 最近交易: " + " | ".join(
                f"{t.get('strategy_mode')} {t.get('reason')} {t.get('realized_pnl', 0):+.2f}U"
                for t in recent
            ))
        else:
            parts.append("- 最近交易: 无（尚未平仓任何模拟单）")
    else:
        parts.append("- 实操数据: 账本不可用（未初始化）")

    # 回测排行（若最近跑过，从缓存读）
    try:
        from .backtest import _BACKTEST_CACHE
        if _BACKTEST_CACHE:
            newest = max(_BACKTEST_CACHE.values(), key=lambda item: item[0])
            candles = newest[1]
            from .backtest import backtest_all
            results = backtest_all(candles, include_trades=False)
            top = [r for r in results if r.get("ok")][:3]
            if top:
                parts.append("- 最近回测 Top3: " + " | ".join(
                    f"{r['strategy_mode']} {r['net_pnl_usdt']:+.1f}U 胜率{r['win_rate_pct']}%"
                    for r in top
                ))
    except Exception:  # noqa: BLE001 - 上下文拼装失败不影响对话
        pass

    return "\n".join(parts) if parts else "- 实操数据: 无"


# ---------------------------------------------------------------------------
# DeepSeek 调用（官方原生 Responses API，OpenAI Responses 格式，零依赖）
# ---------------------------------------------------------------------------

def _extract_output_text(body):
    """从 Responses API 响应中提取输出文本（output[] → message → output_text）。"""
    outputs = body.get("output", []) if isinstance(body, dict) else []
    parts = []
    for item in outputs:
        if not isinstance(item, dict) or item.get("type") != "message":
            continue
        content = item.get("content") or []
        for part in content:
            if isinstance(part, dict) and part.get("type") == "output_text":
                parts.append(part.get("text", ""))
    text = "".join(parts).strip()
    if not text:
        raise PaperBotError(f"DeepSeek 响应无输出文本: {str(body)[:200]}")
    return text


def _call_deepseek(instructions, input_items, api_key, model, base_url, temperature=0.6):
    """调用 DeepSeek 原生 Responses API（POST {base_url}/responses）。返回回复文本。

    - instructions：系统提示（作为第一条 system 消息）
    - input_items：对话历史消息数组（Responses API 无状态，需自带完整上下文）
    """
    if not api_key:
        raise PaperBotError("尚未配置 DeepSeek API Key。请在「AI 学习导师」面板右上角配置。")
    endpoint = f"{base_url.rstrip('/')}{RESPONSES_PATH}"
    payload = {
        "model": model,
        "instructions": instructions,
        "input": input_items,
        "temperature": temperature,
        "max_output_tokens": MAX_OUTPUT_TOKENS,
        "stream": False,
    }
    request = Request(
        endpoint,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )
    try:
        with urlopen(request, timeout=REQUEST_TIMEOUT_SECONDS) as response:
            body = json.load(response)
    except HTTPError as exc:
        detail = ""
        try:
            detail = exc.read().decode("utf-8", errors="replace")[:300]
        except Exception:  # noqa: BLE001
            pass
        raise PaperBotError(f"DeepSeek API 错误 (HTTP {exc.code}): {detail}") from exc
    except URLError as exc:
        raise PaperBotError(f"无法连接 DeepSeek API: {exc.reason}") from exc
    except OSError as exc:
        raise PaperBotError(f"DeepSeek API 请求失败: {exc}") from exc

    content = _extract_output_text(body)
    return content[:MAX_RESPONSE_CHARS]


# ---------------------------------------------------------------------------
# 对话入口
# ---------------------------------------------------------------------------

def tutor_chat(message, mode=MODE_CHAT, reset=False, state_path=None):
    """导师对话。mode=chat 自由问答；mode=socratic 苏格拉底反问教学。

    reset=True 时清空会话后开始（socratic 模式开新课时用）。
    """
    message = str(message or "").strip()
    if not message:
        raise PaperBotError("消息不能为空。")
    if mode not in (MODE_CHAT, MODE_SOCRATIC):
        raise PaperBotError(f"mode must be one of {[MODE_CHAT, MODE_SOCRATIC]}.")
    config = load_tutor_config()
    if not config["api_key"]:
        raise PaperBotError("尚未配置 DeepSeek API Key。请在「AI 学习导师」面板右上角配置。")

    if reset:
        clear_session()
    history = _load_session()
    if not history:
        history = [{"role": "system", "content": build_system_prompt()}]

    # 苏格拉底模式的会话起始引导：若历史只有 system（新课），注入引导指令
    if mode == MODE_SOCRATIC and len([m for m in history if m["role"] != "system"]) == 0:
        context = build_context_payload(state_path)
        history = history[:1] + [{
            "role": "system",
            "content": (
                "【当前实操数据】\n" + context + "\n【教学动作】\n"
                "现在开始一节苏格拉底式教学课。先观察用户实操数据，从发现的一个问题"
                "（或值得深挖的概念）切入，**只问一个引导性问题**，不要自己回答。"
                "开头用一句话点出本节课主题，然后提问。"
            ),
        }]

    history.append({"role": "user", "content": message})

    # Responses API 拆分：第一条 system 作为 instructions，其余（引导 system + 对话）作为 input
    instructions = history[0]["content"] if history and history[0].get("role") == "system" else build_system_prompt()
    input_items = history[1:] if history and history[0].get("role") == "system" else history
    reply = _call_deepseek(instructions, input_items, config["api_key"], config["model"], config["base_url"])
    history.append({"role": "assistant", "content": reply})
    _save_session(history)

    return {
        "ok": True,
        "reply": reply,
        "mode": mode,
        "session_count": len([m for m in history if m["role"] != "system"]),
        "configured": True,
    }
