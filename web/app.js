const els = {
  connectionStatus: document.querySelector("#connectionStatus"),
  topbarPrice: document.querySelector("#topbarPrice"),
  topbarPriceValue: document.querySelector("#topbarPriceValue"),
  topbarChangeValue: document.querySelector("#topbarChangeValue"),
  nextStepTitle: document.querySelector("#nextStepTitle"),
  nextStepText: document.querySelector("#nextStepText"),
  dataStatusText: document.querySelector("#dataStatusText"),
  primaryActionBtn: document.querySelector("#primaryActionBtn"),
  primaryActionHint: document.querySelector("#primaryActionHint"),
  stepper: document.querySelector("#stepper"),
  toastHost: document.querySelector("#toastHost"),
  balanceInput: document.querySelector("#balanceInput"),
  riskInput: document.querySelector("#riskInput"),
  leverageInput: document.querySelector("#leverageInput"),
  proposalCooldownInput: document.querySelector("#proposalCooldownInput"),
  strategyModeSelect: document.querySelector("#strategyModeSelect"),
  modeStrict: document.querySelector("#modeStrict"),
  modePractice: document.querySelector("#modePractice"),
  strategyModeText: document.querySelector("#strategyModeText"),
  checklistBadge: document.querySelector("#checklistBadge"),
  checklistSummary: document.querySelector("#checklistSummary"),
  checklistView: document.querySelector("#checklistView"),
  saveSettingsBtn: document.querySelector("#saveSettingsBtn"),
  settingsStatusText: document.querySelector("#settingsStatusText"),
  initBtn: document.querySelector("#initBtn"),
  proposeBtn: document.querySelector("#proposeBtn"),
  scanBtn: document.querySelector("#scanBtn"),
  placeBtn: document.querySelector("#placeBtn"),
  tickBtn: document.querySelector("#tickBtn"),
  cancelBtn: document.querySelector("#cancelBtn"),
  pauseBtn: document.querySelector("#pauseBtn"),
  resumeBtn: document.querySelector("#resumeBtn"),
  pauseStatusText: document.querySelector("#pauseStatusText"),
  preflightBtn: document.querySelector("#preflightBtn"),
  preflightStatusText: document.querySelector("#preflightStatusText"),
  preflightChecksView: document.querySelector("#preflightChecksView"),
  autoStartBtn: document.querySelector("#autoStartBtn"),
  autoStopBtn: document.querySelector("#autoStopBtn"),
  autoModeInput: document.querySelector("#autoModeInput"),
  autoIntervalInput: document.querySelector("#autoIntervalInput"),
  autoMaxErrorInput: document.querySelector("#autoMaxErrorInput"),
  autoStatusText: document.querySelector("#autoStatusText"),
  autoResetBtn: document.querySelector("#autoResetBtn"),
  autoConfirmInput: document.querySelector("#autoConfirmInput"),
  emergencyStopBtn: document.querySelector("#emergencyStopBtn"),
  benchStatusText: document.querySelector("#benchStatusText"),
  benchView: document.querySelector("#benchView"),
  benchStartBtn: document.querySelector("#benchStartBtn"),
  benchStopBtn: document.querySelector("#benchStopBtn"),
  benchIntervalInput: document.querySelector("#benchIntervalInput"),
  benchStrategyGroup: document.querySelector("#benchStrategyGroup"),
  backtestIntervalInput: document.querySelector("#backtestIntervalInput"),
  backtestDaysInput: document.querySelector("#backtestDaysInput"),
  backtestRunBtn: document.querySelector("#backtestRunBtn"),
  backtestView: document.querySelector("#backtestView"),
  backtestMeta: document.querySelector("#backtestMeta"),
  backtestCurveCanvas: document.querySelector("#backtestCurveCanvas"),
  backtestCurveLegend: document.querySelector("#backtestCurveLegend"),
  backtestCurveMeta: document.querySelector("#backtestCurveMeta"),
  tutorStatusText: document.querySelector("#tutorStatusText"),
  tutorConfigToggle: document.querySelector("#tutorConfigToggle"),
  tutorConfigBox: document.querySelector("#tutorConfigBox"),
  tutorKeyInput: document.querySelector("#tutorKeyInput"),
  tutorModelInput: document.querySelector("#tutorModelInput"),
  tutorSaveBtn: document.querySelector("#tutorSaveBtn"),
  tutorModeGroup: document.querySelector("#tutorModeGroup"),
  tutorMessages: document.querySelector("#tutorMessages"),
  tutorInput: document.querySelector("#tutorInput"),
  tutorSendBtn: document.querySelector("#tutorSendBtn"),
  tutorClearBtn: document.querySelector("#tutorClearBtn"),
  reviewCountBadge: document.querySelector("#reviewCountBadge"),
  breakdownView: document.querySelector("#breakdownView"),
  reviewsView: document.querySelector("#reviewsView"),
  refreshBtn: document.querySelector("#refreshBtn"),
  exportStateBtn: document.querySelector("#exportStateBtn"),
  backupRefreshBtn: document.querySelector("#backupRefreshBtn"),
  backupCountBadge: document.querySelector("#backupCountBadge"),
  backupsView: document.querySelector("#backupsView"),
  clearLogBtn: document.querySelector("#clearLogBtn"),
  marketPriceValue: document.querySelector("#marketPriceValue"),
  marketChangeValue: document.querySelector("#marketChangeValue"),
  equityValue: document.querySelector("#equityValue"),
  dailyPnlValue: document.querySelector("#dailyPnlValue"),
  drawdownValue: document.querySelector("#drawdownValue"),
  riskValue: document.querySelector("#riskValue"),
  planBadge: document.querySelector("#planBadge"),
  tradeCountBadge: document.querySelector("#tradeCountBadge"),
  riskEventBadge: document.querySelector("#riskEventBadge"),
  standardRiskValue: document.querySelector("#standardRiskValue"),
  maxRiskCapValue: document.querySelector("#maxRiskCapValue"),
  dailyRiskRemainingValue: document.querySelector("#dailyRiskRemainingValue"),
  dailyRiskLimitValue: document.querySelector("#dailyRiskLimitValue"),
  maxLeverageValue: document.querySelector("#maxLeverageValue"),
  controlStateValue: document.querySelector("#controlStateValue"),
  proposalCooldownValue: document.querySelector("#proposalCooldownValue"),
  lastProposalValue: document.querySelector("#lastProposalValue"),
  netPnlValue: document.querySelector("#netPnlValue"),
  realizedPnlValue: document.querySelector("#realizedPnlValue"),
  unrealizedPnlValue: document.querySelector("#unrealizedPnlValue"),
  winRateValue: document.querySelector("#winRateValue"),
  profitFactorValue: document.querySelector("#profitFactorValue"),
  currentDrawdownValue: document.querySelector("#currentDrawdownValue"),
  plansView: document.querySelector("#plansView"),
  positionsView: document.querySelector("#positionsView"),
  ordersView: document.querySelector("#ordersView"),
  riskEventsView: document.querySelector("#riskEventsView"),
  tradesView: document.querySelector("#tradesView"),
  equitySnapshotsView: document.querySelector("#equitySnapshotsView"),
  equityCurveCanvas: document.querySelector("#equityCurveCanvas"),
  equityCurveText: document.querySelector("#equityCurveText"),
  klineCanvas: document.querySelector("#klineCanvas"),
  klineOverlay: document.querySelector("#klineOverlay"),
  intervalSwitch: document.querySelector("#intervalSwitch"),
  klineMeta: document.querySelector("#klineMeta"),
  logView: document.querySelector("#logView"),
};

const AUTO_REFRESH_SECONDS = 15;

let latestStatus = null;
let primaryAction = "scan";
let lastMarketPrice = null;
let connectionState = "connecting";
let refreshCountdown = 0;

function fmt(value, digits = 2) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "--";
  return Number(value).toFixed(digits);
}

function fmtPrice(value) {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "--";
  return Number(value).toLocaleString("en-US", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

function escapeHtml(value) {
  return String(value ?? "").replace(/[&<>"']/g, (char) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    "\"": "&quot;",
    "'": "&#39;",
  }[char]));
}

function dismissToast(item) {
  if (!item || !item.isConnected || item.classList.contains("leaving")) return;
  item.classList.add("leaving");
  window.setTimeout(() => item.remove(), 170);
}

function toast(message, type = "ok") {
  if (!els.toastHost) return;
  while (els.toastHost.children.length >= 4) {
    els.toastHost.firstElementChild.remove();
  }
  const item = document.createElement("div");
  item.className = `toast ${type}`;
  const msg = document.createElement("div");
  msg.className = "toast-msg";
  msg.textContent = message;
  const close = document.createElement("button");
  close.className = "toast-close";
  close.type = "button";
  close.setAttribute("aria-label", "关闭提示");
  close.textContent = "×";
  close.addEventListener("click", () => dismissToast(item));
  item.append(msg, close);
  els.toastHost.appendChild(item);
  window.setTimeout(() => dismissToast(item), 4200);
}

function log(label, payload) {
  const time = new Date().toLocaleTimeString();
  els.logView.textContent = `[${time}] ${label}\n${JSON.stringify(payload, null, 2)}\n\n` + els.logView.textContent;
}

document.getElementById("logout").addEventListener("click", async () => {
  await api("/logout", {});
  window.location.replace("/login");
});

async function api(path, body = null) {
  setBusy(true);
  try {
    const options = body
      ? { method: "POST", headers: { "Content-Type": "application/json", "X-Paper-CSRF": "1" }, body: JSON.stringify(body) }
      : { method: "GET" };
    const response = await fetch(path, options);
    if (response.status === 401) window.location.replace("/login");
    const payload = await response.json();
    if (!response.ok || payload.ok === false) throw new Error(payload.error || `HTTP ${response.status}`);
    connectionState = "ok";
    refreshCountdown = AUTO_REFRESH_SECONDS;
    renderConnectionPill();
    return payload;
  } catch (error) {
    connectionState = "error";
    renderConnectionPill();
    log("错误", { message: error.message });
    toast(`操作失败：${error.message}`, "error");
    throw error;
  } finally {
    setBusy(false);
  }
}

function renderConnectionPill() {
  const el = els.connectionStatus;
  if (!el) return;
  if (connectionState === "ok") {
    el.className = "status-pill ok";
    el.textContent = refreshCountdown > 0 ? `已连接 · ${refreshCountdown}s` : "已连接";
    el.title = "每 15 秒自动刷新一次状态";
  } else if (connectionState === "error") {
    el.className = "status-pill error";
    el.textContent = "连接异常";
    el.title = "无法连接本地 paper_server，请确认服务已启动";
  } else {
    el.className = "status-pill";
    el.textContent = "连接中";
    el.title = "";
  }
}

function bindLoading(button, handler) {
  if (!button) return;
  button.addEventListener("click", (event) => {
    button.classList.add("is-loading");
    Promise.resolve()
      .then(() => handler(event))
      .catch(() => {})
      .finally(() => button.classList.remove("is-loading"));
  });
}

function setBusy(busy) {
  [
    els.primaryActionBtn,
    els.initBtn,
    els.proposeBtn,
    els.scanBtn,
    els.placeBtn,
    els.tickBtn,
    els.cancelBtn,
    els.pauseBtn,
    els.resumeBtn,
    els.preflightBtn,
    els.autoStartBtn,
    els.autoStopBtn,
    els.autoResetBtn,
    els.saveSettingsBtn,
    els.refreshBtn,
    els.exportStateBtn,
    els.backupRefreshBtn,
  ].forEach((button) => {
    if (button) button.disabled = busy;
  });
}

function fmtTime(value) {
  if (!value) return "--";
  if (typeof value === "number") return new Date(value).toLocaleTimeString();
  return String(value).replace("T", " ").replace("Z", " UTC");
}

function pnlClass(value) {
  const number = Number(value);
  if (number > 0) return "positive";
  if (number < 0) return "negative";
  return "";
}

function renderDataLine(status) {
  const statusMap = {
    live: "实时",
    stale: "滞后",
    unavailable: "不可用",
    unknown: "未知",
  };
  const marketText = statusMap[status.market_status] || status.market_status || "未知";
  const age = Number.isFinite(Number(status.market_age_seconds))
    ? `${fmt(status.market_age_seconds, 1)} 秒`
    : "--";
  const tickText = status.last_tick_at ? fmtTime(status.last_tick_at) : "尚未刷新";
  const actionMap = {
    processed: "已处理新 K 线",
    already_processed: "同一 K 线已跳过重复成交",
    placed: "已挂单",
    cancelled: "已取消",
    initialized: "已初始化",
    paused: "已暂停新草案",
    resumed: "已恢复新草案",
  };
  const actionText = actionMap[status.last_action] || status.last_action || "无";
  const auto = status.auto_tick || {};
  const autoMode = auto.mode === "scan" ? "Scan" : "Tick";
  const autoText = auto.halted_at
    ? `自动已熔断，${autoMode}`
    : (auto.running ? `自动运行中，${autoMode}，每 ${fmt(auto.interval_seconds, 0)} 秒` : "自动未启动");
  els.dataStatusText.textContent = `行情：${marketText}（延迟 ${age}）· 上次刷新：${tickText} · 账本：${actionText} · ${autoText}`;
}

function renderPauseStatus(status) {
  if (status.trading_paused) {
    const reason = status.pause_reason ? ` · ${status.pause_reason}` : "";
    els.pauseStatusText.textContent = `已暂停${reason}`;
    els.pauseStatusText.className = "warning";
    return;
  }
  els.pauseStatusText.textContent = "可生成新计划";
  els.pauseStatusText.className = "positive";
}

function renderAutoStatus(autoTick) {
  const auto = autoTick || {};
  if (document.activeElement !== els.autoMaxErrorInput && auto.max_consecutive_errors) {
    els.autoMaxErrorInput.value = String(auto.max_consecutive_errors);
  }
  const runningText = auto.halted_at ? "已熔断" : (auto.running ? "运行中" : "已停止");
  const modeText = auto.mode === "scan"
    ? (auto.auto_confirm ? "Scan·自动挂单" : "Scan·只出草案")
    : "Tick";
  const intervalText = Number.isFinite(Number(auto.interval_seconds))
    ? `${fmt(auto.interval_seconds, 0)} 秒`
    : "--";
  const lastTickText = auto.last_tick_at ? fmtTime(auto.last_tick_at) : "尚未执行";
  const consecutiveText = `连续错误 ${auto.consecutive_error_count || 0}/${auto.max_consecutive_errors || 3}`;
  const errorText = auto.last_error ? `；最近错误：${auto.last_error}` : "";
  const haltText = auto.halt_reason ? `；熔断：${auto.halt_reason}` : "";
  const text = `${runningText} · ${modeText} · 间隔 ${intervalText} · 成功 ${auto.tick_count || 0} 次 · 错误 ${auto.error_count || 0} 次 · ${consecutiveText} · 上次 ${lastTickText}${errorText}${haltText}`;
  els.autoStatusText.textContent = text;
  els.autoStatusText.className = auto.halted_at ? "summary-meta warning" : "summary-meta";
  els.autoStatusText.title = text;
}

function renderPreflight(payload) {
  const status = payload.status || "unknown";
  const statusText = {
    pass: "自检通过",
    warn: "自检有警告",
    fail: "自检失败",
  }[status] || "自检未知";
  const failed = (payload.checks || []).filter((check) => check.status === "fail").length;
  const warned = (payload.checks || []).filter((check) => check.status === "warn").length;
  els.preflightStatusText.textContent = `${statusText} · 失败 ${failed} · 警告 ${warned}`;
  els.preflightStatusText.className = status === "fail" ? "negative" : (status === "warn" ? "warning" : "positive");
  renderPreflightChecks(payload.checks || []);
}

function renderPreflightChecks(checks) {
  const labelMap = {
    pass: "通过",
    warn: "警告",
    fail: "失败",
    skip: "跳过",
  };
  els.preflightChecksView.className = checks.length ? "preflight-checks" : "preflight-checks empty";
  els.preflightChecksView.innerHTML = checks.length
    ? checks.map((check) => {
        const details = Object.keys(check.details || {}).length
          ? `<small class="details">${escapeHtml(JSON.stringify(check.details))}</small>`
          : "";
        const remediation = check.remediation
          ? `<small class="remediation">处理建议：${escapeHtml(check.remediation)}</small>`
          : "";
        return `
          <article class="preflight-check ${escapeHtml(check.status || "skip")}">
            <strong>${escapeHtml(labelMap[check.status] || check.status || "--")}</strong>
            <span>${escapeHtml(check.name || "--")} · ${escapeHtml(check.message || "--")}</span>
            ${remediation}
            ${details}
          </article>
        `;
      }).join("")
    : "尚未运行自检";
}

function updateStepper(activeStep) {
  if (!els.stepper) return;
  els.stepper.querySelectorAll(".step").forEach((stepEl) => {
    const step = Number(stepEl.dataset.step);
    stepEl.classList.remove("active", "done");
    if (step < activeStep) stepEl.classList.add("done");
    if (step === activeStep) stepEl.classList.add("active");
  });
}

function setPrimaryAction(action, label, hint, disabled = false) {
  primaryAction = action;
  if (!els.primaryActionBtn) return;
  els.primaryActionBtn.textContent = label;
  els.primaryActionBtn.disabled = disabled;
  if (els.primaryActionHint) els.primaryActionHint.textContent = hint;
}

function setNextStep(status) {
  const hasPlan = (status.pending_plans || []).length > 0;
  const hasOrders = (status.open_orders || []).length > 0;
  const hasPosition = Boolean(status.position);
  const firstOrder = status.open_orders?.[0];
  const firstPlan = status.pending_plans?.[0];

  // highlight relevant buttons
  [els.scanBtn, els.proposeBtn, els.placeBtn, els.tickBtn].forEach((btn) => {
    if (!btn) return;
    btn.classList.remove("primary");
  });

  if (status.risk_locked) {
    updateStepper(1);
    els.nextStepTitle.textContent = "今天已达风控线，先休息";
    els.nextStepText.textContent = "日内累计亏损已到上限，系统不再生成新计划。可以继续观察持仓，或等下一天再练。";
    setPrimaryAction("none", "今日风控已锁定", "这是保护机制，不是故障。可到下方「风险 / 事件」查看详情。", true);
    return;
  }

  if (status.trading_paused) {
    updateStepper(hasPosition || hasOrders ? 3 : 1);
    els.nextStepTitle.textContent = "新计划已暂停";
    els.nextStepText.textContent = "你已暂停生成新草案。已有挂单和持仓仍可继续刷新模拟；想继续出计划请点「恢复」。";
    setPrimaryAction("resume", "恢复生成新计划", "恢复后可以再次扫描或生成草案。");
    return;
  }

  if (status.proposal_control?.cooldown_remaining_seconds > 0 && !hasPosition && !hasOrders && !hasPlan) {
    const remain = Number(status.proposal_control.cooldown_remaining_seconds);
    const remainText = remain >= 60
      ? `约 ${Math.ceil(remain / 60)} 分钟`
      : `约 ${Math.ceil(remain)} 秒`;
    const lastReason = status.proposal_control.last_proposal_reason;
    const lastStatus = status.proposal_control.last_proposal_status;
    updateStepper(1);
    els.nextStepTitle.textContent = "请稍等冷却结束";
    if (lastStatus === "wait") {
      els.nextStepText.textContent = `上次判断是「观望」${lastReason ? `：${lastReason}` : ""}。短冷却 ${remainText} 后可再扫；观望时不会生成草案，所以无法挂单。`;
    } else {
      els.nextStepText.textContent = `草案冷却还剩 ${remainText}。有计划时请先确认或取消；没有计划则等冷却结束后再扫。`;
    }
    setPrimaryAction("tick", "先刷新一次行情", "冷却期间可以刷新行情，熟悉价格变化。");
    els.tickBtn.classList.add("primary");
    return;
  }

  if (hasPosition) {
    updateStepper(4);
    els.nextStepTitle.textContent = "已有持仓：盯盘并推进模拟";
    els.nextStepText.textContent = "系统会在刷新时检查止盈/止损。价格不利时可能触发止损，有利时可能分批止盈。";
    setPrimaryAction("tick", "刷新并检查持仓", "每点一次都会用最新行情推进模拟。");
    els.tickBtn.classList.add("primary");
    return;
  }

  if (hasOrders) {
    updateStepper(3);
    const distance = firstOrder?.distance_to_market_pct;
    const distanceText = Number.isFinite(Number(distance))
      ? `第一档挂单距现价约 ${fmt(distance, 2)}%。`
      : "";
    els.nextStepTitle.textContent = "挂单等待价格触发";
    els.nextStepText.textContent = `限价单要等价格走到附近才会成交。${distanceText}反复点刷新，或开启自动运行。若不想等了，可取消挂单。`;
    setPrimaryAction("tick", "刷新并模拟成交", "价格没到挂单价时不会成交，这是正常的。");
    els.tickBtn.classList.add("primary");
    return;
  }

  if (hasPlan) {
    updateStepper(2);
    const maxLoss = firstPlan?.max_loss_usdt;
    const lossText = Number.isFinite(Number(maxLoss)) ? `最大模拟亏损约 ${fmt(maxLoss, 2)} U。` : "";
    els.nextStepTitle.textContent = "有一份做空计划待确认";
    els.nextStepText.textContent = `请先看「当前计划」是否合理。${lossText}接受就确认挂单；不接受就取消。`;
    setPrimaryAction("place", "确认这份模拟挂单", "确认后才会变成限价挂单，不会动真钱。");
    els.placeBtn.classList.add("primary");
    return;
  }

  updateStepper(1);
  els.nextStepTitle.textContent = "从「扫描一次」开始";
  els.nextStepText.textContent = "系统会读取 BTC 真实行情，判断现在是否适合模拟做空，并给出入场、止损、止盈计划。";
  setPrimaryAction("scan", "扫描一次（推荐）", "这是新手最该点的按钮：看行情 + 尝试出计划。");
  els.scanBtn.classList.add("primary");
}

const STRATEGY_MODE_TEXT = {
  strict: "严格模式 · 条件不够就观望（默认）",
  practice: "练习模式 · 放宽出单，计划会标注 practice",
  meanrev: "均值回归 · 短线超买挂空，等回落向均线",
  trend: "趋势跟随 · 双均线弱势 + 4h 下降，回抽挂空",
  breakout: "突破做空 · 临近或跌破 30 日低点时挂空",
  grid: "做空网格 · 震荡市分批挂空（高风险练习）",
  funding: "资金费率偏向 · 多头持续付费过热 + 价格承压挂空",
  volume: "缩量反弹空 · 缩量反弹=动能衰竭，均线压力挂空",
  weekly: "周线共振空 · 周线下降 + 日线弱势共振挂空",
  combo: "多因子共振 · 结构/费率/量能/周线 ≥2 确认挂空（三维共振）",
};

const STRATEGY_MODE_VALUES = ["strict", "practice", "meanrev", "trend", "breakout", "grid", "funding", "volume", "weekly", "combo"];

function checkedStrategyMode() {
  const checked = document.querySelector('input[name="strategyMode"]:checked');
  return checked?.value || "strict";
}

function currentStrategyMode() {
  const fromRadio = checkedStrategyMode();
  if (fromRadio && fromRadio !== "strict") return fromRadio;
  if (els.strategyModeSelect?.value) return els.strategyModeSelect.value;
  return "strict";
}

function setStrategyModeUI(mode) {
  const value = STRATEGY_MODE_VALUES.includes(mode) ? mode : "strict";
  const radio = document.querySelector(`input[name="strategyMode"][value="${value}"]`);
  if (radio) radio.checked = true;
  if (els.strategyModeSelect) els.strategyModeSelect.value = value;
  if (els.strategyModeText) {
    els.strategyModeText.textContent = STRATEGY_MODE_TEXT[value] || STRATEGY_MODE_TEXT.strict;
  }
}

function renderChecklist(checklist, statusHint = null) {
  if (!els.checklistView) return;
  if (!checklist || !Array.isArray(checklist.checks) || !checklist.checks.length) {
    els.checklistView.className = "checklist-view empty";
    els.checklistView.textContent = "扫描或生成草案后，这里会显示 4h / 均线 / 支撑 / 压力 差哪一条。";
    if (els.checklistBadge) els.checklistBadge.textContent = "--";
    if (els.checklistSummary) {
      els.checklistSummary.textContent = statusHint || "尚未评估做空条件。";
    }
    return;
  }
  const passed = checklist.passed_count ?? checklist.checks.filter((c) => c.passed && !c.informational).length;
  const total = checklist.total_count ?? checklist.checks.filter((c) => !c.informational).length;
  if (els.checklistBadge) els.checklistBadge.textContent = `${passed}/${total}`;
  if (els.checklistSummary) {
    els.checklistSummary.textContent = statusHint
      || checklist.calibration_note
      || `已通过 ${passed}/${total} 项核心条件。`;
  }
  els.checklistView.className = "checklist-view";
  els.checklistView.innerHTML = checklist.checks.map((check) => {
    const kind = check.informational ? "info" : (check.passed ? "pass" : "fail");
    const mark = check.informational ? "参考" : (check.passed ? "通过" : "未过");
    return `
      <article class="checklist-item ${kind}">
        <strong>${escapeHtml(mark)}</strong>
        <span>
          <strong style="color:inherit;display:block;margin-bottom:2px;">${escapeHtml(check.label || check.id || "--")}</strong>
          ${escapeHtml(check.detail || "")}
          ${Number.isFinite(Number(check.gap_pct)) ? `<small> · 差距 ${escapeHtml(String(check.gap_pct))}%</small>` : ""}
        </span>
      </article>
    `;
  }).join("");
}

function humanizeProposalResult(payload) {
  const root = payload?.proposal || payload;
  const status = root?.status || payload?.status || payload?.tick?.status;
  const reason = root?.reason || payload?.reason || payload?.last_proposal_reason;
  const checklist = root?.setup_checklist || payload?.setup_checklist;
  if (checklist) {
    renderChecklist(
      checklist,
      status === "wait"
        ? `观望：${reason || "条件不足"}`
        : (status === "placeable" ? "已满足出单路径，可确认挂单。" : null),
    );
  }

  if (status === "placeable") {
    const practice = root?.plan?.practice || root?.practice || payload?.plan?.practice;
    return practice
      ? "练习模式已生成可确认草案（含演示单）。请到「当前计划」查看后确认挂单。"
      : "已生成可确认的做空草案。请到「当前计划」查看，再点确认挂单。";
  }
  if (status === "wait") {
    return `当前不宜做空，未生成草案（因此无法挂单）。原因：${reason || "短线空头确认不足"}。可看「做空条件检查」，或切换练习模式练流程。`;
  }
  if (status === "cooldown") {
    const remain = root?.cooldown_remaining_seconds ?? payload?.cooldown_remaining_seconds;
    const remainText = Number.isFinite(Number(remain)) ? `约还剩 ${Math.ceil(Number(remain))} 秒。` : "";
    return `${reason || "草案生成冷却中。"}${remainText}`;
  }
  if (status === "paused") return "新草案已暂停，请先恢复。";
  if (status === "risk_locked") return "今日亏损已达上限，停止生成新计划。";
  if (status === "skipped" || status === "rejected") {
    return `暂未生成草案：${reason || "当前行情不满足条件"}`;
  }
  if (payload?.status === "placed") return "已确认为模拟挂单。";
  if (status === "processed") return "已刷新行情并推进模拟。";
  if (status === "already_processed") return "同一分钟 K 线已处理过，未重复成交。";
  return null;
}

function renderStatus(status) {
  latestStatus = status;
  const settings = status.settings || {};
  const mode = status.strategy_mode || settings.strategy_mode || "strict";
  if (document.activeElement?.name !== "strategyMode") {
    setStrategyModeUI(mode);
  }
  if (document.activeElement !== els.proposalCooldownInput) {
    const cooldown = settings.proposal_cooldown_seconds || status.proposal_control?.configured_cooldown_seconds;
    if (cooldown) els.proposalCooldownInput.value = String(cooldown);
    els.settingsStatusText.textContent = "设置已同步";
  }
  if (els.autoConfirmInput && document.activeElement !== els.autoConfirmInput) {
    els.autoConfirmInput.checked = Boolean(settings.auto_confirm_orders);
  }
  if (status.last_setup_checklist) {
    const last = status.proposal_control || {};
    const hint = last.last_proposal_status === "wait"
      ? `上次观望：${last.last_proposal_reason || "条件不足"}`
      : (last.last_proposal_status === "placeable" ? "上次已生成可挂单草案。" : null);
    renderChecklist(status.last_setup_checklist, hint);
  }
  const market = status.market || {};
  const price = Number(market.price);
  const changePct = Number(market.change_pct_24h);
  els.marketPriceValue.textContent = Number.isFinite(price) ? fmtPrice(price) : "--";
  els.marketChangeValue.textContent = Number.isFinite(changePct)
    ? `${changePct >= 0 ? "+" : ""}${fmt(changePct, 2)}%`
    : "--";
  els.marketChangeValue.className = changePct < 0 ? "negative" : "positive";
  if (Number.isFinite(price) && els.topbarPriceValue) {
    els.topbarPriceValue.textContent = fmtPrice(price);
    if (lastMarketPrice !== null && price !== lastMarketPrice && els.topbarPrice) {
      const flashClass = price > lastMarketPrice ? "flash-up" : "flash-down";
      els.topbarPrice.classList.remove("flash-up", "flash-down");
      void els.topbarPrice.offsetWidth;
      els.topbarPrice.classList.add(flashClass);
    }
    lastMarketPrice = price;
  }
  if (Number.isFinite(changePct) && els.topbarChangeValue) {
    els.topbarChangeValue.textContent = `${changePct >= 0 ? "+" : ""}${fmt(changePct, 2)}%`;
    els.topbarChangeValue.className = `change ${changePct < 0 ? "negative" : "positive"}`;
  }
  els.equityValue.textContent = `${fmt(status.equity)} U`;
  els.dailyPnlValue.textContent = `${fmt(status.daily_realized_pnl)} U`;
  els.dailyPnlValue.className = Number(status.daily_realized_pnl) < 0 ? "negative" : "positive";
  els.drawdownValue.textContent = `${fmt(status.max_drawdown_pct, 2)}%`;
  els.riskValue.textContent = status.risk_locked ? "锁定" : (status.trading_paused ? "暂停" : "正常");
  els.riskValue.className = status.risk_locked || status.trading_paused ? "warning" : "positive";
  renderDataLine(status);
  renderPauseStatus(status);
  renderAutoStatus(status.auto_tick);
  renderRiskSummary(status.risk_summary || {}, status.risk_events || [], status.proposal_control || {});
  setNextStep(status);

  const plans = status.pending_plans || [];
  els.planBadge.textContent = String(plans.length);
  els.plansView.className = plans.length ? "" : "empty";
  els.plansView.innerHTML = plans.length
    ? renderSimplePlan(plans[0])
    : "暂无草案。点上方绿色大按钮或「扫描一次」，让系统根据行情生成计划。";

  els.positionsView.className = status.position ? "" : "empty";
  els.positionsView.innerHTML = status.position ? renderPosition(status.position) : "暂无持仓。挂单成交后会出现在这里。";
  els.ordersView.innerHTML = (status.open_orders || []).map(renderOrder).join("");
  renderPerformance(status.performance || {});
  renderTrades(status.closed_trades || []);
  renderEquitySnapshots(status.equity_snapshots || []);
  renderEquityCurve(status.equity_snapshots || []);
}

function renderSimplePlan(plan) {
  const entries = (plan.entries || []).map((entry) => `${entry.price} / ${entry.contracts}张`).join("；");
  const tps = (plan.take_profits || []).map((tp) => fmt(tp.price, 1)).join(" / ");
  const practiceTag = plan.practice ? " · 练习/演示" : "";
  const multiplier = Number(plan.risk_multiplier || 1);
  const confluence = plan.setup_checklist?.flags?.confluence;
  const confluenceTag = Number.isFinite(Number(confluence))
    ? `<div class="confluence-tag">多因子共振 ${confluence}/4${multiplier > 1 ? ` · 风险比例 ×${multiplier}` : ""}</div>`
    : (multiplier > 1 ? `<div class="confluence-tag">风险比例 ×${multiplier}</div>` : "");
  return `
    <article class="simple-card">
      <div class="headline-row">
        <strong>做空草案（待你确认）${practiceTag}</strong>
        <span>${escapeHtml(plan.plan_id)}</span>
      </div>
      ${confluenceTag}
      <div class="big-risk">最大模拟亏损 ${fmt(plan.max_loss_usdt, 2)} U</div>
      <div class="simple-list">
        <p><span>模式</span>${escapeHtml(plan.strategy_mode || "--")}${plan.practice ? "（放宽）" : ""}</p>
        <p><span>类型</span>${escapeHtml(plan.setup_type || "--")}</p>
        <p><span>入场挂单</span>${escapeHtml(entries || "--")}</p>
        <p><span>止损价</span>${fmt(plan.stop_loss, 1)}</p>
        <p><span>止盈价</span>${escapeHtml(tps || "--")}</p>
        <p><span>所需保证金</span>${fmt(plan.required_margin_usdt, 2)} U</p>
        <p><span>策略理由</span>${escapeHtml(plan.reason || "--")}</p>
      </div>
      <p class="hint">看完上面几项，若能接受风险，点「确认为模拟挂单」；不想做就点取消。</p>
    </article>
  `;
}

function renderPosition(position) {
  return `
    <article class="simple-card">
      <div class="headline-row">
        <strong>${escapeHtml(position.side)} 持仓中</strong>
        <span>${escapeHtml(position.position_id)}</span>
      </div>
      <div class="simple-list">
        <p><span>开仓均价</span>${fmt(position.entry_price, 1)}</p>
        <p><span>剩余张数</span>${escapeHtml(String(position.remaining_contracts))} 张</p>
        <p><span>止损价</span>${fmt(position.stop_loss, 1)}</p>
        <p><span>已实现盈亏</span>${fmt(position.realized_pnl, 4)} U</p>
      </div>
    </article>
  `;
}

function renderOrder(order) {
  const distance = Number.isFinite(Number(order.distance_to_market_pct))
    ? `${fmt(order.distance_to_market_pct, 2)}%`
    : "--";
  return `
    <article class="order-line">
      <strong>${escapeHtml(order.side)}</strong>
      <span>${fmt(order.price, 1)}</span>
      <span>${escapeHtml(String(order.contracts))} 张</span>
      <span>距现价 ${distance}</span>
    </article>
  `;
}

function renderPerformance(performance) {
  els.tradeCountBadge.textContent = String(performance.trade_count || 0);
  els.netPnlValue.textContent = `${fmt(performance.net_pnl_usdt, 4)} U`;
  els.netPnlValue.className = pnlClass(performance.net_pnl_usdt);
  els.realizedPnlValue.textContent = `${fmt(performance.realized_pnl_usdt, 4)} U`;
  els.realizedPnlValue.className = pnlClass(performance.realized_pnl_usdt);
  els.unrealizedPnlValue.textContent = `${fmt(performance.unrealized_pnl_usdt, 4)} U`;
  els.unrealizedPnlValue.className = pnlClass(performance.unrealized_pnl_usdt);
  els.winRateValue.textContent = `${fmt(performance.win_rate_pct, 2)}%`;
  els.profitFactorValue.textContent = performance.profit_factor === null || performance.profit_factor === undefined
    ? "--"
    : fmt(performance.profit_factor, 2);
  els.currentDrawdownValue.textContent = `${fmt(performance.current_drawdown_pct, 2)}%`;
  els.currentDrawdownValue.className = Number(performance.current_drawdown_pct) > 0 ? "warning" : "";
}

function renderRiskSummary(riskSummary, riskEvents, proposalControl) {
  els.riskEventBadge.textContent = String(riskEvents.length || 0);
  els.standardRiskValue.textContent = `${fmt(riskSummary.standard_risk_usdt, 2)} U`;
  els.maxRiskCapValue.textContent = `${fmt(riskSummary.max_risk_usdt, 2)} U`;
  els.dailyRiskRemainingValue.textContent = `${fmt(riskSummary.daily_loss_remaining_usdt, 2)} U`;
  els.dailyRiskRemainingValue.className = Number(riskSummary.daily_loss_remaining_usdt) <= 0 ? "warning" : "positive";
  els.dailyRiskLimitValue.textContent = `${fmt(riskSummary.daily_loss_limit_usdt, 2)} U`;
  els.maxLeverageValue.textContent = `${fmt(riskSummary.max_leverage, 0)}x`;
  const controlText = riskSummary.risk_locked
    ? "日损锁定"
    : (riskSummary.trading_paused ? "手动暂停" : "运行中");
  els.controlStateValue.textContent = controlText;
  els.controlStateValue.className = riskSummary.risk_locked || riskSummary.trading_paused ? "warning" : "positive";
  const cooldownRemaining = Number(proposalControl.cooldown_remaining_seconds || 0);
  els.proposalCooldownValue.textContent = cooldownRemaining > 0
    ? `${Math.ceil(cooldownRemaining / 60)} 分钟`
    : "可生成";
  els.proposalCooldownValue.className = cooldownRemaining > 0 ? "warning" : "positive";
  els.lastProposalValue.textContent = proposalControl.last_proposal_status || "--";
  els.lastProposalValue.className = proposalControl.last_proposal_status === "cooldown" ? "warning" : "";
  renderRiskEvents(riskEvents);
}

function renderRiskEvents(events) {
  els.riskEventsView.className = events.length ? "history-list" : "empty";
  els.riskEventsView.innerHTML = events.length
    ? events.slice().reverse().map((event) => `
        <article class="history-line">
          <strong>${escapeHtml(event.event_type || "--")}</strong>
          <span>${escapeHtml(event.reason || "--")}</span>
          <small>${fmtTime(event.created_at)}</small>
        </article>
      `).join("")
    : "暂无风控事件";
}

function renderTrades(trades) {
  els.tradesView.className = trades.length ? "history-list" : "empty";
  els.tradesView.innerHTML = trades.length
    ? trades.slice().reverse().map((trade) => `
        <article class="history-line">
          <strong class="${pnlClass(trade.realized_pnl)}">${fmt(trade.realized_pnl, 4)} U</strong>
          <span>${escapeHtml(trade.reason || "--")} · ${escapeHtml(String(trade.contracts))} 张 · ${fmt(trade.exit_price, 1)}</span>
          <small>${fmtTime(trade.closed_at)}</small>
        </article>
      `).join("")
    : "暂无已平仓交易";
}

function renderEquitySnapshots(snapshots) {
  els.equitySnapshotsView.className = snapshots.length ? "history-list" : "empty";
  els.equitySnapshotsView.innerHTML = snapshots.length
    ? snapshots.slice(-10).reverse().map((snapshot) => `
        <article class="history-line">
          <strong>${fmt(snapshot.equity, 4)} U</strong>
          <span>${escapeHtml(snapshot.source || "tick")} · 标记价 ${fmt(snapshot.mark_price, 1)} · 未实现 ${fmt(snapshot.unrealized_pnl, 4)} U</span>
          <small>${fmtTime(snapshot.created_at)}</small>
        </article>
      `).join("")
    : "暂无 tick 快照";
}

function renderBackups(payload) {
  const backups = payload.backups || [];
  els.backupCountBadge.textContent = String(backups.length);
  els.backupsView.className = backups.length ? "history-list" : "empty";
  els.backupsView.innerHTML = backups.length
    ? backups.slice(0, 10).map((backup) => `
        <article class="history-line">
          <strong>${escapeHtml(backup.name || "--")}</strong>
          <span>${fmt(Number(backup.size_bytes) / 1024, 2)} KB · 保留上限 ${payload.retention_count || "--"} 个</span>
          <small>${fmtTime(backup.modified_at)}</small>
        </article>
      `).join("")
    : "暂无账本备份。重置账户时会自动备份。";
}

function renderEquityCurve(snapshots) {
  const canvas = els.equityCurveCanvas;
  const context = canvas.getContext("2d");
  const width = canvas.clientWidth || canvas.width;
  const height = canvas.clientHeight || canvas.height;
  const scale = window.devicePixelRatio || 1;
  if (canvas.width !== Math.floor(width * scale) || canvas.height !== Math.floor(height * scale)) {
    canvas.width = Math.floor(width * scale);
    canvas.height = Math.floor(height * scale);
  }
  context.setTransform(scale, 0, 0, scale, 0, 0);
  context.clearRect(0, 0, width, height);

  const points = snapshots
    .map((snapshot) => ({
      equity: Number(snapshot.equity),
      time: snapshot.created_at,
    }))
    .filter((point) => Number.isFinite(point.equity));

  context.fillStyle = "#12151a";
  context.fillRect(0, 0, width, height);

  if (points.length < 2) {
    els.equityCurveText.textContent = points.length === 1
      ? `仅 1 个快照：${fmt(points[0].equity, 4)} U`
      : "暂无权益快照";
    context.fillStyle = "#8b96a3";
    context.font = "13px system-ui, sans-serif";
    context.fillText("需要至少 2 个刷新快照才能画曲线", 18, Math.round(height / 2));
    return;
  }

  const padding = { top: 18, right: 18, bottom: 30, left: 58 };
  const chartWidth = Math.max(1, width - padding.left - padding.right);
  const chartHeight = Math.max(1, height - padding.top - padding.bottom);
  const values = points.map((point) => point.equity);
  const minValue = Math.min(...values);
  const maxValue = Math.max(...values);
  const range = maxValue - minValue || Math.max(1, Math.abs(maxValue) * 0.01);
  const lower = minValue - range * 0.08;
  const upper = maxValue + range * 0.08;
  const yFor = (value) => padding.top + (upper - value) / (upper - lower) * chartHeight;
  const xFor = (index) => padding.left + index / (points.length - 1) * chartWidth;

  context.strokeStyle = "#262d38";
  context.lineWidth = 1;
  context.beginPath();
  for (let i = 0; i <= 4; i += 1) {
    const y = padding.top + (chartHeight / 4) * i;
    context.moveTo(padding.left, y);
    context.lineTo(width - padding.right, y);
  }
  context.stroke();

  context.fillStyle = "#8b96a3";
  context.font = "12px system-ui, sans-serif";
  context.fillText(`${fmt(upper, 2)} U`, 10, padding.top + 4);
  context.fillText(`${fmt(lower, 2)} U`, 10, height - padding.bottom + 4);

  const startEquity = points[0].equity;
  const endEquity = points[points.length - 1].equity;

  // 起始权益基准虚线：一眼看出当前在水上还是水下
  const baselineY = yFor(startEquity);
  context.save();
  context.setLineDash([5, 5]);
  context.strokeStyle = "rgba(139, 150, 163, 0.55)";
  context.beginPath();
  context.moveTo(padding.left, baselineY);
  context.lineTo(width - padding.right, baselineY);
  context.stroke();
  context.restore();
  context.fillStyle = "#8b96a3";
  context.fillText(`起始 ${fmt(startEquity, 2)} U`, padding.left + 4, baselineY - 5);

  const lineColor = endEquity >= startEquity ? "#3fce8a" : "#ff6f6f";
  const gradient = context.createLinearGradient(0, padding.top, 0, height - padding.bottom);
  gradient.addColorStop(0, `${lineColor}44`);
  gradient.addColorStop(1, `${lineColor}05`);

  context.beginPath();
  points.forEach((point, index) => {
    const x = xFor(index);
    const y = yFor(point.equity);
    if (index === 0) context.moveTo(x, y);
    else context.lineTo(x, y);
  });
  context.strokeStyle = lineColor;
  context.lineWidth = 2;
  context.stroke();

  context.lineTo(width - padding.right, height - padding.bottom);
  context.lineTo(padding.left, height - padding.bottom);
  context.closePath();
  context.fillStyle = gradient;
  context.fill();

  context.fillStyle = lineColor;
  const lastX = xFor(points.length - 1);
  const lastY = yFor(endEquity);
  context.beginPath();
  context.arc(lastX, lastY, 4, 0, Math.PI * 2);
  context.fill();

  const change = endEquity - startEquity;
  els.equityCurveText.textContent = `${points.length} 个快照 · ${fmt(startEquity, 4)} U → ${fmt(endEquity, 4)} U · ${change >= 0 ? "+" : ""}${fmt(change, 4)} U`;
}

/* ---------- 实时 K 线蜡烛图 ---------- */

const klineState = { interval: "Min60", candles: [] };

function fmtKlinePrice(value) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "--";
  return number >= 1000
    ? number.toLocaleString("en-US", { maximumFractionDigits: 1 })
    : number.toFixed(2);
}

function fmtKlineTime(ms, interval) {
  const d = new Date(ms);
  const hh = String(d.getHours()).padStart(2, "0");
  const mm = String(d.getMinutes()).padStart(2, "0");
  const md = `${d.getMonth() + 1}-${d.getDate()}`;
  if (interval === "Day1" || interval === "Week1") return md;
  if (interval === "Hour4") return `${md} ${hh}时`;
  return `${hh}:${mm}`;
}

function drawKlineMA(ctx, candles, period, xFor, yFor, color) {
  if (candles.length < period) return;
  ctx.save();
  ctx.strokeStyle = color;
  ctx.lineWidth = 1.5;
  ctx.beginPath();
  let started = false;
  for (let i = period - 1; i < candles.length; i += 1) {
    let sum = 0;
    for (let j = i - period + 1; j <= i; j += 1) sum += candles[j].close;
    const x = xFor(i);
    const y = yFor(sum / period);
    if (!started) { ctx.moveTo(x, y); started = true; } else ctx.lineTo(x, y);
  }
  ctx.stroke();
  ctx.restore();
}

function drawKlineHLine(ctx, price, yFor, x1, x2, color, label) {
  const y = yFor(price);
  ctx.save();
  ctx.setLineDash([6, 4]);
  ctx.strokeStyle = color;
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(x1, y);
  ctx.lineTo(x2, y);
  ctx.stroke();
  ctx.setLineDash([]);
  ctx.fillStyle = color;
  ctx.font = "10px system-ui, sans-serif";
  ctx.fillText(label, x1 + 4, y - 4);
  ctx.restore();
}

const klineCursor = { active: false, index: -1, x: 0, y: 0 };

function klineGeometry() {
  // 底层 + 光标层共享的几何计算（含双 canvas 尺寸同步）
  const canvas = els.klineCanvas;
  const candles = klineState.candles || [];
  const width = canvas.clientWidth || canvas.width;
  const height = canvas.clientHeight || canvas.height;
  const scale = window.devicePixelRatio || 1;
  [canvas, els.klineOverlay].forEach((el) => {
    if (!el) return;
    if (el.width !== Math.floor(width * scale) || el.height !== Math.floor(height * scale)) {
      el.width = Math.floor(width * scale);
      el.height = Math.floor(height * scale);
    }
  });
  const padLeft = 10, padRight = 62, padTop = 14, padBottom = 46;
  const volHeight = Math.round((height - padTop - padBottom) * 0.16);
  const priceHeight = height - padTop - padBottom - volHeight - 8;
  const chartWidth = width - padLeft - padRight;
  const orderPrices = (latestStatus?.open_orders || []).map((o) => Number(o.price)).filter(Number.isFinite);
  const position = latestStatus?.position;
  const stopPrice = position ? Number(position.stop_loss) : null;
  const tpPrices = position
    ? (position.take_profits || []).map((t) => Number(t?.price ?? t)).filter(Number.isFinite)
    : [];
  let lo = Infinity;
  let hi = -Infinity;
  candles.forEach((c) => { lo = Math.min(lo, c.low); hi = Math.max(hi, c.high); });
  [...orderPrices, stopPrice, ...tpPrices].forEach((p) => {
    if (Number.isFinite(p)) { lo = Math.min(lo, p); hi = Math.max(hi, p); }
  });
  if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) hi = lo + 1;
  const rangePad = (hi - lo) * 0.06;
  lo -= rangePad;
  hi += rangePad;
  return {
    width, height, scale,
    padLeft, padRight, padTop, padBottom, volHeight, priceHeight, chartWidth,
    lo, hi, orderPrices, stopPrice, tpPrices, candles,
    xFor: (i) => padLeft + ((i + 0.5) / candles.length) * chartWidth,
    yFor: (v) => padTop + ((hi - v) / (hi - lo)) * priceHeight,
    candleW: Math.max(1, (chartWidth / candles.length) * 0.62),
  };
}

function renderKlineChart() {
  const canvas = els.klineCanvas;
  if (!canvas) return;
  const g = klineGeometry();
  const ctx = canvas.getContext("2d");
  ctx.setTransform(g.scale, 0, 0, g.scale, 0, 0);
  ctx.clearRect(0, 0, g.width, g.height);
  ctx.fillStyle = "#12151a";
  ctx.fillRect(0, 0, g.width, g.height);
  const candles = g.candles;
  if (candles.length < 2) {
    ctx.fillStyle = "#8b96a3";
    ctx.font = "13px system-ui, sans-serif";
    ctx.fillText("K 线数据加载中…", 18, Math.round(g.height / 2));
    return;
  }
  const { padLeft, padRight, padTop, padBottom, volHeight, priceHeight, chartWidth, lo, hi, xFor, yFor, candleW } = g;

  // 网格 + 右侧价格轴
  ctx.strokeStyle = "#262d38";
  ctx.fillStyle = "#8b96a3";
  ctx.font = "11px system-ui, sans-serif";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i += 1) {
    const v = lo + ((hi - lo) * i) / 4;
    const y = yFor(v);
    ctx.beginPath();
    ctx.moveTo(padLeft, y);
    ctx.lineTo(g.width - padRight, y);
    ctx.stroke();
    ctx.fillText(fmtKlinePrice(v), g.width - padRight + 6, y + 3);
  }

  // 底部时间轴
  const timeStep = Math.max(1, Math.floor(candles.length / 5));
  for (let i = 0; i < candles.length; i += timeStep) {
    ctx.fillText(fmtKlineTime(candles[i].time, klineState.interval), xFor(i) - 14, g.height - padBottom + 16);
  }

  // 成交量柱（底部小区，淡色）
  const maxVol = Math.max(...candles.map((c) => c.volume), 1);
  candles.forEach((c, i) => {
    const up = c.close >= c.open;
    const vh = (c.volume / maxVol) * volHeight;
    ctx.fillStyle = up ? "rgba(63,206,138,0.26)" : "rgba(255,111,111,0.26)";
    ctx.fillRect(xFor(i) - candleW / 2, g.height - padBottom - vh, candleW, vh);
  });

  // 蜡烛（绿涨红跌，与权益曲线一致）
  candles.forEach((c, i) => {
    const x = xFor(i);
    const up = c.close >= c.open;
    const color = up ? "#3fce8a" : "#ff6f6f";
    ctx.strokeStyle = color;
    ctx.fillStyle = color;
    ctx.beginPath();
    ctx.moveTo(x, yFor(c.high));
    ctx.lineTo(x, yFor(c.low));
    ctx.stroke();
    const bodyTop = yFor(Math.max(c.open, c.close));
    const bodyH = Math.max(1, yFor(Math.min(c.open, c.close)) - bodyTop);
    ctx.fillRect(x - candleW / 2, bodyTop, candleW, bodyH);
  });

  // 均线
  drawKlineMA(ctx, candles, 7, xFor, yFor, "#f0b90b");
  drawKlineMA(ctx, candles, 14, xFor, yFor, "#b37feb");

  // 挂单 / 止损 / 止盈标记线
  g.orderPrices.forEach((p) => drawKlineHLine(ctx, p, yFor, padLeft, g.width - padRight, "#6ea8fe", `挂 ${fmtKlinePrice(p)}`));
  if (Number.isFinite(g.stopPrice)) drawKlineHLine(ctx, g.stopPrice, yFor, padLeft, g.width - padRight, "#ff6f6f", `止损 ${fmtKlinePrice(g.stopPrice)}`);
  g.tpPrices.forEach((p) => drawKlineHLine(ctx, p, yFor, padLeft, g.width - padRight, "#3fce8a", `盈 ${fmtKlinePrice(p)}`));

  // 当前价虚线 + 标签
  const last = candles[candles.length - 1];
  const yLast = yFor(last.close);
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "#eef2f4";
  ctx.beginPath();
  ctx.moveTo(padLeft, yLast);
  ctx.lineTo(g.width - padRight, yLast);
  ctx.stroke();
  ctx.restore();
  ctx.fillStyle = "#eef2f4";
  ctx.fillRect(g.width - padRight, yLast - 9, padRight - 4, 18);
  ctx.fillStyle = "#0c0e11";
  ctx.font = "bold 11px system-ui, sans-serif";
  ctx.fillText(fmtKlinePrice(last.close), g.width - padRight + 4, yLast + 4);

  if (els.klineMeta) {
    const chg = ((last.close - candles[0].open) / candles[0].open) * 100;
    els.klineMeta.textContent = `${candles.length} 根 · ${fmtKlinePrice(candles[0].open)} → ${fmtKlinePrice(last.close)} · ${chg >= 0 ? "+" : ""}${chg.toFixed(2)}%`;
  }
}

function klineRoundRect(ctx, x, y, w, h, r) {
  ctx.beginPath();
  ctx.moveTo(x + r, y);
  ctx.arcTo(x + w, y, x + w, y + h, r);
  ctx.arcTo(x + w, y + h, x, y + h, r);
  ctx.arcTo(x, y + h, x, y, r);
  ctx.arcTo(x, y, x + w, y, r);
  ctx.closePath();
}

function renderKlineCursor() {
  // 光标层：十字线 + 悬停蜡烛 OHLC + 价格/时间轴标签（鼠标移动只重绘这一层）
  const overlay = els.klineOverlay;
  if (!overlay) return;
  const g = klineGeometry();
  const ctx = overlay.getContext("2d");
  ctx.setTransform(g.scale, 0, 0, g.scale, 0, 0);
  ctx.clearRect(0, 0, g.width, g.height);
  const candles = g.candles;
  if (!klineCursor.active || candles.length < 2) return;
  const index = Math.max(0, Math.min(candles.length - 1, klineCursor.index));
  const c = candles[index];
  const x = g.xFor(index);
  const y = klineCursor.y;
  const plotBottom = g.height - g.padBottom;

  // 十字虚线
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "rgba(237,241,245,0.5)";
  ctx.lineWidth = 1;
  ctx.beginPath();
  ctx.moveTo(x, g.padTop);
  ctx.lineTo(x, plotBottom);
  ctx.stroke();
  ctx.beginPath();
  ctx.moveTo(g.padLeft, y);
  ctx.lineTo(g.width - g.padRight, y);
  ctx.stroke();
  ctx.restore();

  // 悬停蜡烛高亮描边
  ctx.strokeStyle = "#eef2f4";
  ctx.lineWidth = 1;
  ctx.strokeRect(
    x - g.candleW / 2 - 1,
    g.yFor(c.high) - 1,
    g.candleW + 2,
    Math.max(2, g.yFor(c.low) - g.yFor(c.high) + 2),
  );

  // 右侧价格轴标签（跟随鼠标）
  const priceAtCursor = hiToPrice(g, y);
  ctx.fillStyle = "#eef2f4";
  ctx.fillRect(g.width - g.padRight, y - 9, g.padRight - 4, 18);
  ctx.fillStyle = "#0c0e11";
  ctx.font = "bold 11px system-ui, sans-serif";
  ctx.fillText(fmtKlinePrice(priceAtCursor), g.width - g.padRight + 4, y + 4);

  // 底部时间轴标签（吸附蜡烛）
  const timeText = fmtKlineTime(c.time, klineState.interval);
  ctx.font = "10px system-ui, sans-serif";
  const tw = ctx.measureText(timeText).width + 10;
  ctx.fillStyle = "#eef2f4";
  ctx.fillRect(x - tw / 2, plotBottom + 2, tw, 18);
  ctx.fillStyle = "#0c0e11";
  ctx.fillText(timeText, x - tw / 2 + 5, plotBottom + 15);

  // OHLC tooltip（右上角，跟 TradingView 一致）
  const rows = [
    ["时间", fmtKlineTime(c.time, klineState.interval)],
    ["开", fmtKlinePrice(c.open)],
    ["高", fmtKlinePrice(c.high)],
    ["低", fmtKlinePrice(c.low)],
    ["收", fmtKlinePrice(c.close)],
    ["量", Number(c.volume).toLocaleString("en-US", { maximumFractionDigits: 0 })],
  ];
  const up = c.close >= c.open;
  const accent = up ? "#3fce8a" : "#ff6f6f";
  const pad = 8, rowH = 15, w = 92;
  const h = pad * 2 + rows.length * rowH;
  const tipX = g.width - g.padRight - w - 10;
  const tipY = g.padTop + 6;
  ctx.fillStyle = "rgba(18,21,26,0.94)";
  ctx.strokeStyle = "rgba(50,59,73,0.9)";
  ctx.lineWidth = 1;
  klineRoundRect(ctx, tipX, tipY, w, h, 6);
  ctx.fill();
  ctx.stroke();
  ctx.fillStyle = accent;
  ctx.fillRect(tipX, tipY, 3, h);
  ctx.font = "11px system-ui, sans-serif";
  rows.forEach(([label, value], i) => {
    const ly = tipY + pad + 2 + i * rowH;
    ctx.fillStyle = "#8b96a3";
    ctx.fillText(label, tipX + 12, ly);
    ctx.fillStyle = "#eef2f4";
    ctx.textAlign = "right";
    ctx.fillText(value, tipX + w - 10, ly);
    ctx.textAlign = "left";
  });
}

function hiToPrice(g, y) {
  return g.hi - ((y - g.padTop) / g.priceHeight) * (g.hi - g.lo);
}

function klineCursorFromEvent(event) {
  const overlay = els.klineOverlay;
  if (!overlay) return;
  const rect = overlay.getBoundingClientRect();
  const clientX = event.touches ? event.touches[0].clientX : event.clientX;
  const clientY = event.touches ? event.touches[0].clientY : event.clientY;
  const x = clientX - rect.left;
  const y = clientY - rect.top;
  const g = klineGeometry();
  if (g.candles.length < 2) return;
  const inPriceArea = x >= g.padLeft && x <= g.width - g.padRight && y >= g.padTop && y <= g.height - g.padBottom;
  if (!inPriceArea) {
    if (klineCursor.active) { klineCursor.active = false; renderKlineCursor(); }
    return;
  }
  const index = Math.round(((x - g.padLeft) / g.chartWidth) * (g.candles.length - 1));
  klineCursor.active = true;
  klineCursor.index = Math.max(0, Math.min(g.candles.length - 1, index));
  klineCursor.x = x;
  klineCursor.y = y;
  renderKlineCursor();
}

els.klineOverlay?.addEventListener("mousemove", klineCursorFromEvent);
els.klineOverlay?.addEventListener("touchstart", klineCursorFromEvent, { passive: true });
els.klineOverlay?.addEventListener("touchmove", klineCursorFromEvent, { passive: true });
els.klineOverlay?.addEventListener("mouseleave", () => {
  if (!klineCursor.active) return;
  klineCursor.active = false;
  renderKlineCursor();
});

let klineRequestSeq = 0;

async function fetchKlines(showLoading = false) {
  // 静默拉取：不经过 api()，避免每次刷新闪禁操作按钮
  const seq = ++klineRequestSeq;
  if (showLoading && els.klineMeta) els.klineMeta.textContent = "加载中…";
  try {
    const response = await fetch(`/api/klines?interval=${klineState.interval}&limit=120`);
    const payload = await response.json();
    if (!response.ok || payload.ok === false) throw new Error(payload.error || `HTTP ${response.status}`);
    if (seq !== klineRequestSeq) return; // 过期响应（用户又切了周期）直接丢弃
    klineState.candles = payload.candles || [];
    klineCursor.active = false; // 数据更新，光标状态失效，等鼠标再次移动
    renderKlineChart();
    renderKlineCursor();
  } catch (error) {
    if (seq !== klineRequestSeq) return;
    if (els.klineMeta) els.klineMeta.textContent = "K 线加载失败";
    log("K线加载失败", { message: error.message });
  }
}

els.intervalSwitch?.querySelectorAll("button").forEach((btn) => {
  btn.addEventListener("click", () => {
    els.intervalSwitch.querySelectorAll("button").forEach((b) => b.classList.remove("active"));
    btn.classList.add("active");
    klineState.interval = btn.dataset.interval;
    // 即时反馈：先亮起按钮 + 立即用现有数据重绘（时间轴随周期变化），再异步拉新数据
    renderKlineChart();
    fetchKlines(true);
  });
});

async function refreshStatus(label = "状态") {
  const status = await api("/api/status");
  renderStatus(status);
  log(label, status);
}

async function refreshBackups(label = "备份列表") {
  const payload = await api("/api/backups");
  renderBackups(payload);
  log(label, payload);
}

function toastTypeForProposal(payload) {
  const status = payload?.proposal?.status || payload?.status;
  if (status === "placeable") return "ok";
  if (status === "cooldown" || status === "wait" || status === "paused" || status === "risk_locked") return "warn";
  return "warn";
}

async function runScan() {
  const payload = await api("/api/scan", {
    symbol: "BTCUSDT",
    side: "short",
    risk_pct: Number(els.riskInput.value),
    leverage: Number(els.leverageInput.value),
  });
  log("扫描一次", payload);
  const msg = humanizeProposalResult(payload) || "扫描完成";
  toast(msg, toastTypeForProposal(payload));
  await refreshStatus("扫描后状态");
}

async function runPropose() {
  const payload = await api("/api/propose", {
    symbol: "BTCUSDT",
    side: "short",
    risk_pct: Number(els.riskInput.value),
    leverage: Number(els.leverageInput.value),
  });
  log("生成草案", payload);
  const msg = humanizeProposalResult(payload) || "草案请求完成";
  toast(msg, toastTypeForProposal(payload));
  await refreshStatus("草案后状态");
}

async function runPlace() {
  const plan = latestStatus?.pending_plans?.[0];
  if (!plan) {
    log("确认挂单", { ok: false, error: "没有待确认草案" });
    const last = latestStatus?.proposal_control || {};
    if (last.last_proposal_status === "wait") {
      toast(`无法挂单：上次是「观望」，没有生成计划。原因：${last.last_proposal_reason || "行情不满足做空条件"}`, "warn");
    } else {
      toast("当前没有待确认草案。只有扫描结果为「可挂单」时才能确认挂单。", "warn");
    }
    return;
  }
  const payload = await api("/api/place", { plan_id: plan.plan_id });
  log("确认挂单", payload);
  toast("已确认模拟挂单，接下来等价格触发或点刷新。", "ok");
  await refreshStatus("挂单后状态");
}

async function runTick() {
  const payload = await api("/api/tick", {});
  log("Tick", payload);
  const msg = humanizeProposalResult(payload) || "已刷新行情";
  toast(msg, "ok");
  await refreshStatus("Tick 后状态");
}

async function runResume() {
  const payload = await api("/api/resume", { reason: "manual_resume_from_ui" });
  log("恢复新草案", payload);
  toast("已恢复，可以继续生成新计划。", "ok");
  await refreshStatus("恢复后状态");
}

async function runPrimaryAction() {
  if (primaryAction === "scan") return runScan();
  if (primaryAction === "propose") return runPropose();
  if (primaryAction === "place") return runPlace();
  if (primaryAction === "tick") return runTick();
  if (primaryAction === "resume") return runResume();
  toast("当前没有可执行的下一步。", "warn");
}

bindLoading(els.primaryActionBtn, () => runPrimaryAction());

bindLoading(els.initBtn, async () => {
  if (!confirm("会重置本地模拟账本并重新开 500U（或你设置的金额）。旧账本会自动备份。确认继续？")) return;
  const payload = await api("/api/init", { balance: Number(els.balanceInput.value || 500) });
  log("初始化", payload);
  toast("模拟账户已重置。", "ok");
  await refreshStatus("初始化后状态");
  await refreshBackups("初始化后备份");
});

bindLoading(els.proposeBtn, () => runPropose());
bindLoading(els.scanBtn, () => runScan());
bindLoading(els.placeBtn, () => runPlace());
bindLoading(els.tickBtn, () => runTick());

bindLoading(els.cancelBtn, async () => {
  const hasPlan = latestStatus?.pending_plans?.length > 0;
  const hasOrders = latestStatus?.open_orders?.length > 0;
  if (!hasPlan && !hasOrders) {
    log("取消", { ok: false, error: "当前没有可取消的草案或挂单" });
    toast("当前没有可取消的草案或挂单。", "warn");
    return;
  }
  if (!confirm("确认取消当前所有待确认草案和开放模拟挂单？")) return;
  const payload = await api("/api/cancel", { all: true });
  log("取消", payload);
  toast("已取消草案/挂单。", "ok");
  await refreshStatus("取消后状态");
});

bindLoading(els.pauseBtn, async () => {
  const payload = await api("/api/pause", { reason: "manual_pause_from_ui" });
  log("暂停新草案", payload);
  toast("已暂停生成新草案。", "warn");
  await refreshStatus("暂停后状态");
});

bindLoading(els.resumeBtn, () => runResume());

bindLoading(els.preflightBtn, async () => {
  const payload = await api("/api/preflight", {
    mode: els.autoModeInput.value || "tick",
  });
  renderPreflight(payload);
  log("运行前自检", payload);
  if (payload.status === "pass") toast("自检通过，可以启动自动运行。", "ok");
  else if (payload.status === "warn") toast("自检有警告，请查看详情后再决定。", "warn");
  else toast("自检未通过，请先处理失败项。", "error");
});

bindLoading(els.autoStartBtn, async () => {
  const autoConfirm = Boolean(els.autoConfirmInput?.checked);
  const payload = await api("/api/auto/start", {
    mode: els.autoModeInput.value || "tick",
    interval_seconds: Number(els.autoIntervalInput.value || 60),
    max_consecutive_errors: Number(els.autoMaxErrorInput.value || 3),
    symbol: "BTCUSDT",
    side: "short",
    risk_pct: Number(els.riskInput.value),
    leverage: Number(els.leverageInput.value),
    auto_confirm: autoConfirm,
  });
  if (payload.preflight) renderPreflight(payload.preflight);
  log("启动自动运行", payload);
  const modeText = els.autoModeInput.value === "scan"
    ? (autoConfirm ? "Scan · 自动确认挂单（全自动闭环）" : "Scan · 只出草案")
    : "Tick";
  toast(`自动运行已启动（${modeText}）。`, "ok");
  await refreshStatus("自动运行状态");
});

bindLoading(els.autoStopBtn, async () => {
  const payload = await api("/api/auto/stop", {});
  log("停止自动运行", payload);
  toast("自动运行已停止。", "ok");
  await refreshStatus("自动运行状态");
});

bindLoading(els.emergencyStopBtn, async () => {
  // 急停：停止自动运行 + 取消所有草案与开放挂单
  const stop = await api("/api/auto/stop", {});
  const cancel = await api("/api/cancel", { all: true });
  log("紧急停止", { stop, cancel });
  toast("已紧急停止：自动运行停止，草案与挂单已全部取消。", "warn");
  await refreshStatus("急停后状态");
});

/* ---------- 策略对比（策略实验室） ---------- */

let lastBenchRefresh = 0;

async function refreshBench() {
  try {
    const response = await fetch("/api/bench/status");
    const payload = await response.json();
    if (!response.ok || payload.ok === false) return;
    renderBench(payload.bench || {});
  } catch (_error) {
    // 静默：bench 面板失败不影响主流程
  }
}

function renderBench(bench) {
  if (els.benchStatusText) {
    const text = bench.running
      ? `运行中 · ${bench.strategies.length} 策略 · 每 ${fmt(bench.interval_seconds, 0)}s · 已跑 ${bench.run_count || 0} 轮`
      : (bench.started_at ? "已停止" : "未启动");
    els.benchStatusText.textContent = text;
    els.benchStatusText.className = bench.running ? "summary-meta positive" : "summary-meta";
    els.benchStatusText.title = text;
  }
  const results = bench.results || [];
  els.benchView.className = results.length ? "" : "empty";
  if (!results.length) {
    els.benchView.textContent = "尚未启动。勾选策略后点「启动对比」。";
    return;
  }
  // 与最近一次回测联动：标注每个策略的回测排名（可指导选哪个策略跑实验室）
  const btResults = els.backtestView?._results || [];
  const btRankMap = {};
  btResults.forEach((r, idx) => {
    if (r.ok) btRankMap[r.strategy_mode] = idx + 1;
  });
  els.benchView.innerHTML = `
    <table class="bench-table">
      <thead><tr>
        <th>策略</th><th>权益</th><th>交易</th><th>胜率</th><th>净盈亏</th><th>持仓</th><th>上次信号</th>
      </tr></thead>
      <tbody>
        ${results.map((r) => {
          const pnl = Number(r.net_pnl_usdt);
          const status = escapeHtml(r.last_status || "--");
          const reason = r.last_reason ? ` · ${escapeHtml(String(r.last_reason).slice(0, 36))}` : "";
          const rank = btRankMap[r.strategy_mode];
          const rankBadge = rank
            ? `<span class="bt-rank-badge ${rank <= 3 ? "top" : ""}" title="最近回测排名 #${rank}">#${rank}</span>`
            : "";
          return `<tr>
            <td>${escapeHtml(r.strategy_mode)}${rankBadge}${r.error ? ` <span class="warning" title="${escapeHtml(r.error)}">⚠</span>` : ""}</td>
            <td>${fmt(r.equity, 2)} U</td>
            <td>${r.trade_count ?? 0}</td>
            <td>${fmt(r.win_rate_pct, 1)}%</td>
            <td class="${pnlClass(pnl)}">${pnl >= 0 ? "+" : ""}${fmt(pnl, 2)} U</td>
            <td>${r.has_position ? "持仓" : (r.open_orders ? `${r.open_orders} 单` : "--")}</td>
            <td class="bench-signal" title="${escapeHtml(r.last_reason || "")}">${status}${reason}</td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>`;
}

bindLoading(els.benchStartBtn, async () => {
  const strategies = [...els.benchStrategyGroup.querySelectorAll("input:checked")].map((i) => i.value);
  if (!strategies.length) {
    toast("至少勾选一个策略。", "warn");
    return;
  }
  const payload = await api("/api/bench/start", {
    strategies,
    interval_seconds: Number(els.benchIntervalInput.value || 300),
  });
  log("启动策略对比", payload);
  toast(`策略对比已启动（${strategies.length} 个策略，独立模拟账户）。`, "ok");
  refreshBench();
});

bindLoading(els.benchStopBtn, async () => {
  const payload = await api("/api/bench/stop", {});
  log("停止策略对比", payload);
  toast("策略对比已停止。", "ok");
  refreshBench();
});

/* ---------- 策略回测（历史检验） ---------- */

async function runBacktest(silent = false) {
  const interval = els.backtestIntervalInput.value;
  const days = els.backtestDaysInput.value;
  if (!silent && els.backtestMeta) els.backtestMeta.textContent = "回测运行中…";
  try {
    const payload = await api(`/api/backtest?interval=${encodeURIComponent(interval)}&days=${encodeURIComponent(days)}`);
    renderBacktest(payload);
  } catch (_error) {
    if (!silent && els.backtestMeta) els.backtestMeta.textContent = "回测失败";
    // toast 已由 api() 处理
  }
}

const BT_COLORS = ["#3fce8a", "#6ea8fe", "#b37feb", "#f0b90b", "#ff9f43"];

function renderBacktestCurve(results) {
  const canvas = els.backtestCurveCanvas;
  if (!canvas || !results.length) return;
  const ctx = canvas.getContext("2d");
  const width = canvas.clientWidth || canvas.width;
  const height = canvas.clientHeight || canvas.height;
  const scale = window.devicePixelRatio || 1;
  if (canvas.width !== Math.floor(width * scale) || canvas.height !== Math.floor(height * scale)) {
    canvas.width = Math.floor(width * scale);
    canvas.height = Math.floor(height * scale);
  }
  ctx.setTransform(scale, 0, 0, scale, 0, 0);
  ctx.clearRect(0, 0, width, height);
  ctx.fillStyle = "#12151a";
  ctx.fillRect(0, 0, width, height);

  const top = results.slice(0, 5).map((r) => ({ r, curve: r.equity_curve || [] }))
    .filter((item) => item.curve.length >= 2);
  if (!top.length) {
    ctx.fillStyle = "#8b96a3";
    ctx.font = "13px system-ui, sans-serif";
    ctx.fillText("暂无权益曲线数据", 18, Math.round(height / 2));
    return;
  }

  const pad = { left: 56, right: 14, top: 12, bottom: 22 };
  const plotW = width - pad.left - pad.right;
  const plotH = height - pad.top - pad.bottom;

  let lo = Infinity;
  let hi = -Infinity;
  top.forEach(({ curve }) => {
    curve.forEach((p) => { lo = Math.min(lo, p.equity); hi = Math.max(hi, p.equity); });
  });
  if (!Number.isFinite(lo) || !Number.isFinite(hi) || hi <= lo) hi = lo + 1;
  const rangePad = (hi - lo) * 0.08;
  lo -= rangePad;
  hi += rangePad;

  const xFor = (i, n) => pad.left + (n <= 1 ? plotW : (i / (n - 1)) * plotW);
  const yFor = (v) => pad.top + ((hi - v) / (hi - lo)) * plotH;

  // 网格 + 价格轴
  ctx.strokeStyle = "#262d38";
  ctx.fillStyle = "#8b96a3";
  ctx.font = "11px system-ui, sans-serif";
  ctx.lineWidth = 1;
  for (let i = 0; i <= 4; i += 1) {
    const v = lo + ((hi - lo) * i) / 4;
    const y = yFor(v);
    ctx.beginPath();
    ctx.moveTo(pad.left, y);
    ctx.lineTo(width - pad.right, y);
    ctx.stroke();
    ctx.fillText(fmt(v, 1), 8, y + 3);
  }

  // 起始 500U 基准虚线
  const baseY = yFor(500);
  ctx.save();
  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = "rgba(255,255,255,0.28)";
  ctx.beginPath();
  ctx.moveTo(pad.left, baseY);
  ctx.lineTo(width - pad.right, baseY);
  ctx.stroke();
  ctx.restore();

  top.forEach(({ r, curve }, idx) => {
    const color = BT_COLORS[idx % BT_COLORS.length];
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.8;
    ctx.beginPath();
    curve.forEach((p, i) => {
      const x = xFor(i, curve.length);
      const y = yFor(p.equity);
      if (i === 0) ctx.moveTo(x, y);
      else ctx.lineTo(x, y);
    });
    ctx.stroke();
  });

  if (els.backtestCurveLegend) {
    els.backtestCurveLegend.innerHTML = top.map(({ r }, idx) => {
      const color = BT_COLORS[idx % BT_COLORS.length];
      return `<span><i class="dot" style="background:${color}"></i>${escapeHtml(r.strategy_mode)}</span>`;
    }).join("");
  }
  if (els.backtestCurveMeta) {
    const base = top.find(({ curve }) => curve[0] && Math.abs(curve[0].equity - 500) < 1)
      ? "500U 基准" : "起点归一";
    els.backtestCurveMeta.textContent = `${base} · 阴影区为回撤`;
  }
}

function btTradeRow(trade) {
  const pnl = Number(trade.realized_pnl);
  return `
    <div class="bt-trade">
      <span class="bt-tp" title="${escapeHtml(trade.plan_reason || "")}">${escapeHtml(trade.setup_type || "--")}${trade.plan_reason ? " · " + escapeHtml(String(trade.plan_reason).slice(0, 24)) : ""}</span>
      <span>${fmt(trade.entry_price, 1)} → ${fmt(trade.exit_price, 1)}</span>
      <span>${escapeHtml(trade.reason || "--")}</span>
      <span class="${pnlClass(pnl)}">${pnl >= 0 ? "+" : ""}${fmt(pnl, 2)} U</span>
      <span class="bt-tp">${escapeHtml(String(trade.opened_at || "").slice(5, 16))}</span>
    </div>`;
}

function renderBacktest(payload) {
  const results = payload.results || [];
  els.backtestView._results = results; // 供行点击展开逐笔交易使用
  els.backtestView.className = results.length ? "" : "empty";
  if (!results.length) {
    els.backtestView.textContent = "回测无结果。";
    return;
  }
  const okResults = results.filter((r) => r.ok);
  const maxPnl = Math.max(...okResults.map((r) => Math.abs(Number(r.net_pnl_usdt))), 1);
  const firstOk = okResults[0];
  const windowText = firstOk?.window
    ? `${firstOk.window.bars} 根 · BTC 区间 ${firstOk.window.price_change_pct >= 0 ? "+" : ""}${fmt(firstOk.window.price_change_pct, 2)}%`
    : "";
  if (els.backtestMeta) {
    els.backtestMeta.textContent = `${payload.interval} · ${payload.days} 天 · ${results.length} 策略 · ${windowText}`;
  }
  renderBacktestCurve(okResults);
  els.backtestView.innerHTML = `
    <table class="bench-table">
      <thead><tr>
        <th>排名</th><th>策略</th><th>信号</th><th>成交</th><th>胜率</th><th>净盈亏</th><th>最大回撤</th><th>盈亏比</th><th></th>
      </tr></thead>
      <tbody>
        ${results.map((r, idx) => {
          if (!r.ok) {
            return `<tr><td colspan="9"><span class="warning">${escapeHtml(r.strategy_mode)}：${escapeHtml(r.error || "回测失败")}</span></td></tr>`;
          }
          const pnl = Number(r.net_pnl_usdt);
          const widthPct = Math.max(4, Math.round((Math.abs(pnl) / maxPnl) * 100));
          const rankLabel = idx === 0 ? "1" : (idx === 1 ? "2" : (idx === 2 ? "3" : "·"));
          const rankClass = idx < 3 ? `bt-rank top${idx + 1}` : "bt-rank";
          const hasDetail = (r.trades_detail || []).length > 0;
          return `<tr class="bt-row" data-idx="${idx}" title="${hasDetail ? "点击查看逐笔回测交易" : ""}">
            <td><span class="${rankClass}">${rankLabel}</span></td>
            <td>${escapeHtml(r.strategy_mode)}</td>
            <td>${r.signals ?? 0}</td>
            <td>${r.trades ?? 0}</td>
            <td>${fmt(r.win_rate_pct, 1)}%</td>
            <td class="bt-bar-cell">
              <div class="bt-bar ${pnl < 0 ? "negative" : ""}" style="width:${widthPct}%">
                <span class="bt-bar-label ${pnlClass(pnl)}">${pnl >= 0 ? "+" : ""}${fmt(pnl, 2)} U</span>
              </div>
            </td>
            <td>${fmt(r.max_drawdown_pct, 1)}%</td>
            <td>${r.profit_factor == null ? "--" : fmt(r.profit_factor, 2)}</td>
            <td>${hasDetail ? "▾" : ""}</td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>
    <p class="bt-note">点击任意策略行展开<b>逐笔回测交易</b>（与实盘同一套复盘字段）。回测复用实盘逻辑（限价挂单 · 0.5% 风险 · 3x 杠杆上限 · 日损 2% 锁定），
      并假设全自动连续交易——实际手动确认的频率与累计收益会低很多，请以<b>胜率 / 盈亏比 / 回撤的相对比较</b>为准，
      而非绝对收益数字。
      ${okResults.some((r) => r.notes && r.notes.length) ? "资金费率维度用当前值近似、周线维度用日线聚合近似，funding/volume/weekly/combo 结果仅供参考。" : ""}
      切换周期与天数可观察策略在不同市场状态（趋势/震荡）下的表现差异。</p>`;
}

els.backtestView?.addEventListener("click", (event) => {
  const row = event.target.closest("tr.bt-row");
  if (!row) return;
  const idx = Number(row.dataset.idx);
  const results = (els.backtestView._results || []);
  const r = results[idx];
  if (!r || !r.ok || !(r.trades_detail || []).length) return;
  const existing = row.nextElementSibling;
  if (existing && existing.classList.contains("bt-detail")) {
    existing.remove();
    row.cells[row.cells.length - 1].textContent = "▾";
    return;
  }
  const detail = document.createElement("tr");
  detail.className = "bt-detail";
  detail.innerHTML = `<td colspan="9"><div class="bt-trade-list">
    <div class="bt-trade" style="color:var(--muted)">
      <span>形态 / 理由</span><span>入场 → 出场</span><span>出场原因</span><span>净盈亏</span><span>开仓时间</span>
    </div>
    ${r.trades_detail.map(btTradeRow).join("")}
  </div></td>`;
  row.after(detail);
  row.cells[row.cells.length - 1].textContent = "▴";
});


bindLoading(els.backtestRunBtn, async () => {
  await runBacktest(false);
});

/* ---------- AI 学习导师（苏格拉底式） ---------- */

let tutorSessionStarted = false; // 是否已产生过对话（决定 socratic 首条是否 reset）

function appendTutorMessage(role, text) {
  if (!els.tutorMessages) return;
  const node = document.createElement("div");
  node.className = `tutor-msg ${role === "user" ? "tutor-user" : "tutor-bot"}`;
  node.textContent = text;
  els.tutorMessages.appendChild(node);
  els.tutorMessages.scrollTop = els.tutorMessages.scrollHeight;
  return node;
}

function currentTutorMode() {
  const checked = els.tutorModeGroup?.querySelector('input[name="tutorMode"]:checked');
  return checked ? checked.value : "chat";
}

async function refreshTutorStatus() {
  try {
    const payload = await api("/api/tutor/config");
    if (!els.tutorStatusText) return;
    const status = payload.configured
      ? `已配置 · ${escapeHtml(payload.model)} · ${escapeHtml(payload.api_key_masked || "")}`
      : "未配置 API Key";
    els.tutorStatusText.textContent = status;
    els.tutorStatusText.className = payload.configured ? "summary-meta positive" : "summary-meta";
    if (payload.model && els.tutorModelInput) els.tutorModelInput.value = payload.model;
  } catch (_error) {
    // api() 已 toast
  }
}

async function sendTutorMessage() {
  const text = els.tutorInput.value.trim();
  if (!text) return;
  const mode = currentTutorMode();
  els.tutorInput.value = "";
  appendTutorMessage("user", text);
  const typing = appendTutorMessage("bot", "导师思考中…");
  typing.classList.add("tutor-typing");
  try {
    // socratic 模式且尚无对话时开新课（reset 让导师先提问）
    const reset = mode === "socratic" && !tutorSessionStarted;
    const payload = await api("/api/tutor/chat", {
      message: text,
      mode,
      reset,
    });
    tutorSessionStarted = true;
    typing.remove();
    appendTutorMessage("bot", payload.reply);
  } catch (_error) {
    typing.remove();
    appendTutorMessage("bot", "调用失败：请确认已配置正确的 API Key 与网络（详情见上方 toast）。");
  }
}

els.tutorConfigToggle?.addEventListener("click", () => {
  if (els.tutorConfigBox) els.tutorConfigBox.hidden = !els.tutorConfigBox.hidden;
});

bindLoading(els.tutorSaveBtn, async () => {
  const key = els.tutorKeyInput.value.trim();
  const payload = await api("/api/tutor/config", {
    api_key: key || undefined,
    model: els.tutorModelInput.value,
  });
  els.tutorKeyInput.value = ""; // 不回显 Key
  log("保存导师配置", payload);
  toast(payload.configured ? "导师配置已保存。" : "配置已保存（未填 Key）。", "ok");
  await refreshTutorStatus();
});

els.tutorSendBtn?.addEventListener("click", () => {
  sendTutorMessage().catch(() => {});
});

els.tutorInput?.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    sendTutorMessage().catch(() => {});
  }
});

els.tutorClearBtn?.addEventListener("click", async () => {
  try {
    await api("/api/tutor/clear", {});
    if (els.tutorMessages) els.tutorMessages.innerHTML = "";
    tutorSessionStarted = false;
    appendTutorMessage("bot", "会话已清空。点「反问教学」开一节新苏格拉底课，或直接提问。");
    toast("学习会话已清空。", "ok");
  } catch (_error) {
    // api() 已 toast
  }
});

els.tutorModeGroup?.addEventListener("change", () => {
  const mode = currentTutorMode();
  if (mode === "socratic" && !tutorSessionStarted) {
    appendTutorMessage("bot", "已切换到反问教学。发送任意内容开始新课——我会先根据你的实操数据提出一个问题，你来回答，我再追问。");
  }
});

/* ---------- 交易复盘 ---------- */

let lastReviewRefresh = 0;

async function refreshReviews() {
  try {
    const response = await fetch("/api/reviews");
    const payload = await response.json();
    if (!response.ok || payload.ok === false) return;
    renderReviews(payload);
  } catch (_error) {
    // 静默
  }
}

function fmtHeld(seconds) {
  const value = Number(seconds);
  if (!Number.isFinite(value) || value < 0) return "--";
  if (value < 60) return `${value}s`;
  if (value < 3600) return `${Math.floor(value / 60)}m${value % 60}s`;
  const hours = Math.floor(value / 3600);
  const minutes = Math.floor((value % 3600) / 60);
  return `${hours}h${minutes}m`;
}

function renderReviewCard(review) {
  const pnl = Number(review.realized_pnl);
  const held = fmtHeld(review.held_seconds);
  let checklistHtml = "";
  const checklist = review.checklist;
  if (checklist && Array.isArray(checklist.checks) && checklist.checks.length) {
    const passed = checklist.checks.filter((c) => c.passed && !c.informational).length;
    const total = checklist.checks.filter((c) => !c.informational).length;
    checklistHtml = `
      <details class="faq">
        <summary>入场条件（${passed}/${total} 通过）</summary>
        ${checklist.checks.map((c) => `
          <p class="${c.passed ? "positive" : "warning"}">
            ${c.passed ? "✓" : "✗"} ${escapeHtml(c.label || c.id || "")} · ${escapeHtml(c.detail || "")}
          </p>`).join("")}
      </details>`;
  }
  return `
    <article class="review-card">
      <div class="review-head">
        <strong>${escapeHtml(review.strategy_mode || "--")} · ${escapeHtml(review.setup_type || "--")}</strong>
        <span class="${pnlClass(pnl)}">${pnl >= 0 ? "+" : ""}${fmt(pnl, 2)} U</span>
      </div>
      <div class="review-grid">
        <p><span>入场</span>${fmt(review.entry_price, 1)}</p>
        <p><span>出场</span>${fmt(review.exit_price, 1)}</p>
        <p><span>止损</span>${fmt(review.plan_stop_loss, 1)}</p>
        <p><span>持仓</span>${held}</p>
      </div>
      <p class="review-reason"><span>出场原因</span>${escapeHtml(review.exit_reason || "--")}</p>
      <p class="review-reason"><span>入场理由</span>${escapeHtml(review.entry_reason || "--")}</p>
      ${checklistHtml}
    </article>`;
}

function renderReviews(payload) {
  const breakdown = payload.strategy_breakdown || [];
  const reviews = payload.reviews || [];
  if (els.reviewCountBadge) els.reviewCountBadge.textContent = String(reviews.length);
  els.breakdownView.className = breakdown.length ? "" : "empty";
  els.breakdownView.innerHTML = breakdown.length ? `
    <table class="bench-table">
      <thead><tr><th>策略</th><th>交易</th><th>胜率</th><th>净盈亏</th><th>平均盈亏</th></tr></thead>
      <tbody>
        ${breakdown.map((b) => {
          const pnl = Number(b.net_pnl_usdt);
          return `<tr>
            <td>${escapeHtml(b.strategy_mode)}</td>
            <td>${b.trade_count}</td>
            <td>${fmt(b.win_rate_pct, 1)}%</td>
            <td class="${pnlClass(pnl)}">${pnl >= 0 ? "+" : ""}${fmt(pnl, 2)} U</td>
            <td class="${pnlClass(b.avg_pnl_usdt)}">${fmt(b.avg_pnl_usdt, 2)} U</td>
          </tr>`;
        }).join("")}
      </tbody>
    </table>` : "暂无已平仓交易";
  els.reviewsView.className = reviews.length ? "review-list" : "empty";
  els.reviewsView.innerHTML = reviews.length
    ? reviews.map(renderReviewCard).join("")
    : "暂无已平仓交易";
}

function maybeRefreshReviews() {
  const now = Date.now();
  if (now - lastReviewRefresh >= 30000) {
    lastReviewRefresh = now;
    refreshReviews();
  }
}

bindLoading(els.autoResetBtn, async () => {
  const payload = await api("/api/auto/reset", {});
  log("重置自动熔断", payload);
  toast("熔断状态已重置，可重新启动自动运行。", "ok");
  await refreshStatus("重置后状态");
});

async function saveStrategySettings(partial = {}) {
  const payload = await api("/api/settings", {
    proposal_cooldown_seconds: Number(els.proposalCooldownInput?.value || 180),
    strategy_mode: partial.strategy_mode || currentStrategyMode(),
  });
  els.settingsStatusText.textContent = payload.updated ? "设置已保存" : "设置未变化";
  if (payload.settings?.strategy_mode) setStrategyModeUI(payload.settings.strategy_mode);
  log("保存设置", payload);
  return payload;
}

bindLoading(els.saveSettingsBtn, async () => {
  const payload = await saveStrategySettings();
  toast(payload.updated ? "设置已保存。" : "设置没有变化。", "ok");
  await refreshStatus("设置后状态");
});

els.autoConfirmInput?.addEventListener("change", async () => {
  try {
    const payload = await api("/api/settings", { auto_confirm_orders: els.autoConfirmInput.checked });
    log("保存机器人模式", payload);
    toast(els.autoConfirmInput.checked ? "已开启机器人模式：Scan 出单将自动确认挂单。" : "已关闭机器人模式。", els.autoConfirmInput.checked ? "warn" : "ok");
  } catch (_error) {
    // toast already from api()
  }
});

async function onStrategyModeChange(mode) {
  setStrategyModeUI(mode);
  try {
    const payload = await saveStrategySettings({ strategy_mode: mode });
    toast(`已切换到${STRATEGY_MODE_TEXT[mode]?.split(" ·")[0] || "新策略"}。`, "ok");
    log("切换策略模式", payload);
    await refreshStatus("模式切换后");
  } catch (_error) {
    // toast already from api()
  }
}

document.querySelectorAll('input[name="strategyMode"]').forEach((radio) => {
  radio.addEventListener("change", () => {
    if (radio.checked) onStrategyModeChange(radio.value);
  });
});
els.strategyModeSelect?.addEventListener("change", () => {
  onStrategyModeChange(els.strategyModeSelect.value || "strict");
});

bindLoading(els.refreshBtn, () => refreshStatus());
bindLoading(els.backupRefreshBtn, () => refreshBackups());
bindLoading(els.exportStateBtn, async () => {
  const payload = await api("/api/export/state");
  const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement("a");
  const timestamp = new Date().toISOString().replace(/[:.]/g, "-");
  anchor.href = url;
  anchor.download = `paper_state_export_${timestamp}.json`;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
  log("导出账本", { ok: true, generated_at: payload.generated_at, snapshots: payload.ledger?.equity_snapshots?.length || 0 });
  toast("账本已导出到下载目录。", "ok");
});
els.clearLogBtn.addEventListener("click", () => {
  els.logView.textContent = "";
});

renderConnectionPill();
refreshStatus("启动状态").catch(() => {
  toast("无法连接本地服务。请确认 paper_server 已启动。", "error");
});
refreshBackups("启动备份列表").catch(() => {});
fetchKlines();
refreshBench();
refreshReviews();
runBacktest(true); // 启动静默跑一次策略回测（后端缓存 10 分钟，二次秒回）
refreshTutorStatus(); // 启动加载导师配置状态
// 预热常用周期（并行静默）：让首次切换任意周期即命中后端缓存，秒开渲染
["Min1", "Min5", "Hour4", "Day1"].forEach((interval) => {
  fetch(`/api/klines?interval=${interval}&limit=120`).catch(() => {});
});
window.addEventListener("resize", () => {
  if (latestStatus) renderEquityCurve(latestStatus.equity_snapshots || []);
  renderKlineChart();
  const btResults = els.backtestView?._results;
  if (btResults && btResults.length) {
    renderBacktestCurve(btResults.filter((r) => r.ok));
  }
});

// SSE 实时推送：状态变更秒级到达；断线后由下方 15s 心跳轮询自动兜底
let lastKlineRefresh = 0;

function maybeRefreshKlines() {
  const now = Date.now();
  if (now - lastKlineRefresh >= 15000) {
    lastKlineRefresh = now;
    fetchKlines();
  }
}

function maybeRefreshBench() {
  const now = Date.now();
  if (now - lastBenchRefresh >= 30000) {
    lastBenchRefresh = now;
    refreshBench();
  }
}

function onSseStatus(payload) {
  connectionState = "ok";
  renderStatus(payload);
  renderConnectionPill();
  refreshCountdown = AUTO_REFRESH_SECONDS; // 推迟轮询兜底；SSE 断开会自然归零触发
  maybeRefreshKlines();
  maybeRefreshBench();
  maybeRefreshReviews();
}

if (window.EventSource) {
  const sse = new EventSource("/api/events");
  sse.onmessage = (event) => {
    try {
      const message = JSON.parse(event.data);
      if (message.type === "status" && message.payload) onSseStatus(message.payload);
    } catch (_error) {
      // 忽略坏消息
    }
  };
  sse.onerror = () => {
    // 不重置 countdown：让 15s 轮询接管；EventSource 自动重连
    if (els.connectionStatus && connectionState !== "error") {
      els.connectionStatus.textContent = "SSE 重连中 · 轮询兜底";
      els.connectionStatus.className = "status-pill";
    }
  };
}

// 每秒心跳：倒计时到 0 自动刷新（SSE 断线时的兜底）；标签页隐藏时暂停，回来立即补一次
setInterval(() => {
  if (document.hidden || connectionState !== "ok") return;
  refreshCountdown = Math.max(0, refreshCountdown - 1);
  renderConnectionPill();
  if (refreshCountdown === 0) {
    refreshStatus("自动刷新").catch(() => {});
    fetchKlines();
  }
}, 1000);

document.addEventListener("visibilitychange", () => {
  if (!document.hidden && connectionState === "ok" && refreshCountdown < AUTO_REFRESH_SECONDS - 2) {
    refreshStatus("回到前台刷新").catch(() => {});
    fetchKlines();
  }
});
