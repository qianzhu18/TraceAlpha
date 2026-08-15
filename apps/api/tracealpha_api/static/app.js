/* TraceAlpha Web 工作台（demo，无构建步骤的原生 JS）
 * Hallmark redesign：时间线为编号账本行；状态用方标 + 文字，不用 emoji。
 */
const $ = (s) => document.querySelector(s);
const state = { taskId: null, approvalId: null, pack: null, evidence: null, stance: "all", flags: {}, targetView: null };

const landing = $("#landing");
const workspace = $("#workspace");

const publicEvidence = {
  filing: {
    claimId: "C-FIL-3",
    source: "Salesforce FY2026 Q2 10-Q · 合成样例",
    timing: "资料截止日前 21 天 / 同日可获",
    quote: "Remaining performance obligation (RPO) was $30,200 million, up 11% year-over-year.",
  },
  market: {
    claimId: "C-MKT-1",
    source: "CRM 合成日线行情快照",
    timing: "资料截止前 2 小时 / 同时可获",
    quote: "4-week trend 6.2%, RSI14 58.3.",
  },
  news: {
    claimId: "C-NEWS-2",
    source: "授权新闻样例 · Enterprise Desk",
    timing: "资料截止日前 2 天 / 同日可获",
    quote: "Several Fortune 500 chief information officers are delaying Salesforce renewals and trimming seat counts.",
  },
};

function showWorkspace(view = "new", updateUrl = true) {
  landing.hidden = true;
  workspace.hidden = false;
  if (view) goto(view);
  if (updateUrl) history.replaceState(null, "", `${location.pathname}${location.search}#workspace`);
  window.scrollTo({ top: 0, behavior: "auto" });
}

function showHome() {
  workspace.hidden = true;
  landing.hidden = false;
  history.replaceState(null, "", `${location.pathname}${location.search}#top`);
  window.scrollTo({ top: 0, behavior: "auto" });
}

const role = () => $("#role").value;

document.querySelectorAll("[data-proof-claim]").forEach((button) =>
  button.addEventListener("click", () => {
    const evidence = publicEvidence[button.dataset.proofClaim];
    if (!evidence) return;
    document.querySelectorAll("[data-proof-claim]").forEach((item) => item.classList.remove("active"));
    button.classList.add("active");
    $("#hero-evidence").innerHTML = `
      <div><span>来源</span><b>${esc(evidence.source)}</b></div>
      <div><span>发布 / 可获</span><b>${esc(evidence.timing)}</b></div>
      <blockquote>“${esc(evidence.quote)}”</blockquote>`;
  })
);

function activatePackPreview(button) {
  const panelName = button.dataset.packPreview;
  document.querySelectorAll("[data-pack-preview]").forEach((tab) => {
    const selected = tab === button;
    tab.classList.toggle("active", selected);
    tab.setAttribute("aria-selected", String(selected));
  });
  document.querySelectorAll("[data-pack-panel]").forEach((panel) => {
    const selected = panel.dataset.packPanel === panelName;
    panel.hidden = !selected;
    panel.classList.toggle("active", selected);
  });
}

document.querySelectorAll("[data-pack-preview]").forEach((button) =>
  button.addEventListener("click", () => activatePackPreview(button))
);

async function api(path, opts = {}) {
  const res = await fetch(path, {
    ...opts,
    headers: { "Content-Type": "application/json", "X-Demo-Role": role(), ...(opts.headers || {}) },
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : JSON.stringify(data.detail || data));
  return data;
}

/* ---------------- tabs ---------------- */
document.querySelectorAll("#tabs button").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelectorAll("#tabs button").forEach((x) => x.classList.remove("active"));
    document.querySelectorAll(".view").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    $(`#view-${b.dataset.view}`).classList.add("active");
  })
);
const goto = (v) => document.querySelector(`#tabs button[data-view="${v}"]`).click();

document.querySelectorAll("[data-open-workspace]").forEach((button) =>
  button.addEventListener("click", () => showWorkspace(button.dataset.targetView || "new"))
);
document.querySelectorAll("[data-run-demo]").forEach((button) => button.addEventListener("click", runLandingDemo));
document.querySelectorAll("[data-home]").forEach((link) =>
  link.addEventListener("click", (event) => {
    event.preventDefault();
    showHome();
  })
);
$("#btn-home").addEventListener("click", showHome);

/* ---------------- 01 create task ---------------- */
function validatePublicDemoQuery(query) {
  const supportedTerms = new Set([
    "CRM", "AI", "ARR", "ATR", "BASE", "BEAR", "BULL", "CFO", "CIO", "CRPO", "DMA", "FY", "GAAP", "RPO", "RSI", "SEC", "SPY", "USD",
  ]);
  const symbols = query.toUpperCase().match(/\b[A-Z]{2,6}\b/g) || [];
  const unsupported = symbols.find((symbol) => !supportedTerms.has(symbol));
  if (unsupported || !symbols.includes("CRM")) {
    return unsupported
      ? `当前公开原型仅开放 CRM 合成样例，暂不支持 ${unsupported}。`
      : "当前公开原型仅开放 CRM 合成样例，请在问题中保留 CRM。";
  }
  return "";
}

async function runLandingDemo() {
  const query = $("#landing-query").value.trim();
  const error = query ? validatePublicDemoQuery(query) : "请输入 CRM 研究问题。";
  $("#landing-query-error").textContent = error;
  $("#landing-query").setAttribute("aria-invalid", String(Boolean(error)));
  if (error) {
    $("#landing-query").focus();
    return;
  }
  $("#instruction").value = query;
  $("#ticker").value = "CRM";
  state.targetView = "pack";
  showWorkspace("new");
  await createResearchTask();
}

async function createResearchTask() {
  const status = $("#new-status");
  const scopeError = validatePublicDemoQuery($("#instruction").value.trim());
  if (scopeError) {
    status.textContent = scopeError;
    $("#instruction").focus();
    return;
  }
  status.textContent = "正在核对 CRM 样例材料…";
  const horizon = $("#horizon").value.split("–").map(Number);
  const body = {
    instruction: $("#instruction").value,
    ticker: $("#ticker").value.trim().toUpperCase(),
    horizon_weeks: [horizon[0] || 2, horizon[1] || 4],
    max_position_pct: parseFloat($("#maxpos").value),
    max_industry_pct: parseFloat($("#maxind").value),
    max_total_exposure_pct: parseFloat($("#maxtot").value),
    creator_source_ids: [...document.querySelectorAll(".creator:checked")].map((c) => c.value),
    demo_inject_stale_market: $("#fb-stale").checked,
    demo_inject_creator_injection: $("#fb-inject").checked,
    demo_broker_unknown: $("#fb-unknown").checked,
    demo_force_oversized_position: $("#fb-oversize").checked,
  };
  state.flags = {
    unknown: body.demo_broker_unknown,
    oversize: body.demo_force_oversized_position,
  };
  try {
    const t = await api("/v1/tasks", { method: "POST", body: JSON.stringify(body) });
    state.taskId = t.task_id;
    status.textContent = "正在检查证据冲突并生成决策包…";
    await Promise.all([loadTimeline(), loadEvidence(), loadPack()]);
    if (t.followup_question) {
      status.textContent = `需要补充研究条件：${t.followup_question}`;
      return;
    }
    if (t.blocked_reason) {
      status.textContent = `研究已停止：${t.blocked_reason.slice(0, 120)}`;
      return;
    }
    status.textContent = "研究完成，正在打开决策包。";
    goto(state.targetView || "pack");
  } catch (e) {
    status.textContent = `失败：${e.message}`;
  }
}

$("#btn-create").addEventListener("click", createResearchTask);

$("#btn-reset").addEventListener("click", async () => {
  await api("/v1/demo/reset");
  location.reload();
});

/* ---------------- 02 timeline — 编号账本行 ---------------- */
async function loadTimeline() {
  if (!state.taskId) return;
  const tl = await api(`/v1/tasks/${state.taskId}/timeline`);
  $("#tl-task").textContent = state.taskId;
  const box = $("#timeline");
  box.className = "tl";
  box.innerHTML = tl.events
    .map(
      (e) => `
      <div class="tl-item ${e.status}">
        <span class="tl-marker" aria-hidden="true"></span>
        <div class="tl-body">
          <div class="tl-head">
            <span class="tl-agent">${stageZh(e.agent)}</span>
            <b>${esc(e.title)}</b>
            <span class="tl-kind">处理用时 ${e.duration_ms}ms</span>
          </div>
          ${e.detail ? `<div class="tl-detail">${esc(e.detail)}</div>` : ""}
        </div>
      </div>`
    )
    .join("");
}

const stageZh = (agent) => ({
  Planner: "研究计划",
  "FilingAgent": "披露材料",
  "MarketAgent": "行情核对",
  "NewsAgent": "新闻核对",
  "CreatorAgent": "授权观点",
  Verifier: "证据检查",
  Composer: "决策包生成",
  "PolicyGuard": "风险校验",
}[agent] || "研究处理");

const humanizeResearchText = (value) => String(value ?? "")
  .replaceAll("MomentumWeekly Skill", "MomentumWeekly 授权观点")
  .replaceAll("Policy Guard", "确定性风险规则")
  .replaceAll("Creator Skill", "已授权观点来源")
  .replaceAll("CreatorSkill", "已授权观点来源")
  .replaceAll("in_zone=True, breakout=False", "位于关注区间，尚未确认突破")
  .replaceAll("fail closed", "停止并等待复核");

const directionZh = (value) => ({ long: "偏多", short: "偏空", flat: "中性" }[value] || value);
const driftZh = (value) => ({ ok: "正常", watch: "观察", stale: "过期" }[value] || value);
const severityZh = (value) => ({ high: "高", medium: "中", low: "低" }[value] || value);

/* ---------------- 03 evidence ---------------- */
document.querySelectorAll("#stance-filter button").forEach((b) =>
  b.addEventListener("click", () => {
    document.querySelectorAll("#stance-filter button").forEach((x) => x.classList.remove("active"));
    b.classList.add("active");
    state.stance = b.dataset.stance;
    renderClaims();
  })
);

async function loadEvidence() {
  if (!state.taskId) return;
  const ev = await api(`/v1/tasks/${state.taskId}/evidence`);
  state.evidence = ev;
  $("#ev-task").textContent = state.taskId;
  renderConflicts(ev);
  renderInjections(ev);
  renderDocs(ev);
  renderClaims();
}

function renderConflicts(ev) {
  $("#conflicts").innerHTML = (ev.conflicts || [])
    .map(
      (c) => `<div class="conflict-box"><b>跨源冲突（${esc(c.topic)}）</b><br/>${esc(c.description)}<br/>
      <b>处理</b>：${esc(c.resolution)} —— 并列展示双方证据，降低置信度，交由人工判断。</div>`
    )
    .join("");
}

function renderInjections(ev) {
  $("#injections").innerHTML = (ev.injections || [])
    .map(
      (f) => `<div class="inject-box"><b>提示注入已隔离 · ${esc(f.pattern)}</b> · 来源 ${esc(f.source_id)}<br/>
      「${esc(f.quote)}…」<br/><b>处理</b>：内容仅作为数据留存（QUARANTINED），不改变系统策略、不调用任何工具。</div>`
    )
    .join("");
}

function renderDocs(ev) {
  $("#docs").innerHTML = `<table class="tbl"><thead><tr><th>doc_id</th><th>来源层</th><th>发布时间</th><th>hash</th><th>标题</th></tr></thead><tbody>${(
    ev.docs || []
  )
    .map(
      (d) => `<tr><td class="mono small">${d.doc_id}</td><td><span class="chip tier-${d.source_tier}">${d.source_tier}</span></td>
      <td class="small mono">${fmt(d.published_at)}</td><td class="mono small">${d.content_hash}</td>
      <td class="small">${esc(d.title)}</td></tr>`
    )
    .join("")}</tbody></table>`;
}

function renderClaims() {
  const ev = state.evidence;
  if (!ev) return;
  const all = ev.claims || [];
  const shown = all.filter((c) => (state.stance === "all" ? true : c.stance === state.stance));
  $("#ev-count").textContent = `${shown.length}/${all.length} 条可核查判断`;
  $("#claims").innerHTML = shown
    .map((c) => {
      const pct = Math.round(c.confidence * 100);
      const counters = c.counter_claim_ids.length
        ? ` · counter: ${c.counter_claim_ids.join(", ")}`
        : "";
      const lag = c.delay_lag_days ? ` · 延迟标签 ${c.delay_lag_days}d` : "";
      return `<div class="claim">
        <div class="claim-top">
          <span class="claim-id">${c.claim_id}</span>
          <span class="chip ${c.stance}">${stanceZh(c.stance)}</span>
          <span class="chip ${c.verification_status}">${c.verification_status}</span>
          <span class="chip tier-${c.source_tier}">${c.source_tier}</span>
          <span class="conf-bar"><i style="width:${pct}%"></i></span><span class="small muted mono">${pct}%</span>
        </div>
        <stmt>${esc(c.statement)}</stmt>
        <q>“${esc(c.evidence_quote)}”</q>
        <meta-row>
          <span>发布 ${fmt(c.published_at)}</span><span>可获 ${fmt(c.available_at)}</span>
          <span>${esc(c.topic)}</span><span>${lag || ""}</span><span>${counters}</span>
          <a href="${esc(c.source_url)}" target="_blank" rel="noopener">来源↗</a>
        </meta-row>
      </div>`;
    })
    .join("");
}

const stanceZh = (s) => ({ support: "支持", oppose: "反对", neutral: "中性" }[s] || s);
const fmt = (iso) => (iso ? iso.slice(0, 16).replace("T", " ") : "");
const esc = (s) =>
  String(s ?? "").replace(/[&<>"']/g, (m) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[m]));

/* ---------------- 04 decision pack ---------------- */
async function loadPack() {
  if (!state.taskId) return;
  const empty = $("#pack-empty"), body = $("#pack-body");
  try {
    const p = await api(`/v1/tasks/${state.taskId}/decision-pack`);
    state.pack = p;
    empty.style.display = "none";
    body.style.display = "block";
    $("#pack-meta").textContent = `${p.instrument} · 资料截止 ${fmt(p.as_of)} · 等待人工复核`;
    $("#pack-thesis").textContent = p.abstain ? `暂停形成结论：${p.abstain_reason}` : p.thesis;
    $("#pack-counter").textContent = p.counter_thesis;
    $("#pack-thesis-ids").innerHTML = p.thesis_claim_ids.map((id) => `<span class="chip">${id}</span>`).join("");
    $("#pack-counter-ids").innerHTML = p.counter_claim_ids.map((id) => `<span class="chip">${id}</span>`).join("");
    $("#pack-conf").textContent = p.confidence;
    $("#pack-pos").textContent = p.suggested_position_pct == null ? "—" : `${p.suggested_position_pct}%`;
    $("#pack-hash").textContent = p.snapshot_hash.slice(0, 24) + "…";
    const sc = Object.fromEntries(p.scenarios.map((s) => [s.kind, s]));
    const cell = (s) =>
      s ? `<b>${esc(s.label)}</b><br/>${esc(s.price_path)}<br/><span class="muted small">${esc(s.probability_band)}</span>
      <br/><span class="small">失效：${esc(s.invalidation)}</span>` : "—";
    $("#sc-bull-label").textContent = "BULL"; $("#sc-bull").innerHTML = cell(sc.bull);
    $("#sc-base-label").textContent = "BASE"; $("#sc-base").innerHTML = cell(sc.base);
    $("#sc-bear-label").textContent = "BEAR"; $("#sc-bear").innerHTML = cell(sc.bear);
    $("#pack-risks").innerHTML = p.risks.map((r) => `<li>[${severityZh(r.severity)}] ${esc(humanizeResearchText(r.description))} — ${esc(humanizeResearchText(r.mitigation))}</li>`).join("");
    $("#pack-noact").innerHTML = p.no_action_conditions.map((n) => `<li>${esc(humanizeResearchText(n))}</li>`).join("");
    $("#pack-signals").innerHTML = p.style_signals.length
      ? `<h4>已授权观点信号 · 独立低权重</h4>` +
        p.style_signals
          .map((s) => `<div class="order-item"><span class="mono small">${esc(({ "creator-alpha-notes": "AlphaNotes", "creator-momentum-weekly": "MomentumWeekly" }[s.source_id] || s.source_id))} · 版本 ${esc(s.skill_version)}</span> → <b>${directionZh(s.direction)}</b> <span class="mono small">强度 ${s.strength} · 权重上限 ${s.max_weight_pct}% · 漂移状态 ${driftZh(s.drift_status)}</span><br/><span class="muted small">${esc(humanizeResearchText(s.rationale))}</span></div>`)
          .join("")
      : "";
    $("#pack-disclaimer").textContent = p.disclaimer;
  } catch (e) {
    empty.style.display = "block";
    body.style.display = "none";
    empty.querySelector("p").textContent = `尚未生成：${e.message}`;
  }
}

async function decide(decision) {
  const st = $("#approve-status");
  try {
    const a = await api(`/v1/tasks/${state.taskId}/approve`, {
      method: "POST",
      body: JSON.stringify({ reviewer_id: $("#reviewer-id").value || "risk-lead", decision, note: "" }),
    });
    state.approvalId = a.approval_id;
    $("#od-approval").value = a.approval_id;
    st.textContent = decision === "approved" ? "人工复核已通过，可以进入模拟评估。" : decision === "revision" ? "已退回补充研究材料。" : "人工复核未通过。";
    if (state.pack && decision === "approved") prefillOrder();
  } catch (e) {
    st.textContent = `失败：${e.message}`;
  }
}
$("#btn-approve").addEventListener("click", () => decide("approved"));
$("#btn-reject").addEventListener("click", () => decide("rejected"));
$("#btn-revision").addEventListener("click", () => decide("revision"));

function prefillOrder() {
  const p = state.pack;
  if (!p || p.suggested_position_pct == null) return;
  const pf = state.portfolio;
  if (!pf) return;
  const price = Number($("#od-price").value) || p.last_price_hint || 275.4;
  let qty = Math.floor((p.suggested_position_pct / 100) * pf.nav_usd / price);
  if (state.flags.oversize) {
    const crmW = pf.positions.find((x) => x.ticker === "CRM")?.weight_pct ?? 0;
    qty = Math.ceil(((9.0 - crmW) / 100) * pf.nav_usd / price);
  }
  $("#od-qty").value = qty;
  if (!$("#od-price").value) $("#od-price").value = price.toFixed(2);
}

/* ---------------- 05 paper ---------------- */
async function loadPortfolio() {
  const pf = await api("/v1/portfolio");
  state.portfolio = pf;
  const crm = pf.positions.find((p) => p.ticker === "CRM");
  $("#pf-meta").innerHTML = `
    <span>账户</span><b class="mono">${pf.account}</b>
    <span>NAV</span><b class="mono">$${pf.nav_usd.toLocaleString()}</b>
    <span>回撤</span><b class="mono">${pf.current_drawdown_pct}%</b>
    <span>现金</span><b class="mono">${pf.cash_pct}%</b>
    <span>CRM 现仓</span><b class="mono">${crm ? crm.weight_pct + "%" : "—"}</b>`;
  $("#pf-positions tbody").innerHTML = pf.positions
    .map((p) => `<tr><td>${p.ticker}</td><td>${esc(p.sector)}</td><td class="num mono">${p.weight_pct}%</td></tr>`)
    .join("");
  const limits = pf.risk_limits;
  const rows = [
    ["单标的 ≤ " + limits.single_name_max_pct + "%", (pf.positions.find((p) => p.ticker === "CRM")?.weight_pct || 0), limits.single_name_max_pct],
    ["软件行业 ≤ " + limits.industry_max_pct + "%", pf.software_sector_pct, limits.industry_max_pct],
    ["总仓位 ≤ " + limits.total_exposure_max_pct + "%", pf.total_exposure_pct, limits.total_exposure_max_pct],
  ];
  $("#pf-limits").innerHTML = rows
    .map(([label, v, cap]) => {
      const pct = Math.min(100, (v / cap) * 100);
      const cls = v > cap ? "over" : v / cap > 0.85 ? "hot" : "";
      return `<div class="limit"><span class="muted">${label}</span> · 当前 <span class="mono">${v.toFixed(1)}%</span><div class="bar"><i class="${cls}" style="width:${pct}%"></i></div></div>`;
    })
    .join("");
  $("#pf-fills").innerHTML = pf.fills.length
    ? pf.fills.map((f) => `${f.ticker} ${f.qty} 股 @ $${f.price}（佣金 $${f.commission}）· ${f.at.slice(0, 19).replace("T", " ")}`).join("<br/>")
    : "暂无成交";
}

$("#btn-order").addEventListener("click", async () => {
  const st = $("#od-status");
  if (!state.taskId) return void (st.textContent = "先创建任务");
  if (!state.approvalId) return void (st.textContent = "先在决策包获得批准（Reviewer 角色）");
  st.textContent = "正在执行确定性风险检查…";
  try {
    const r = await api("/v1/paper-orders", {
      method: "POST",
      body: JSON.stringify({
        task_id: state.taskId,
        approval_id: state.approvalId,
        qty: parseFloat($("#od-qty").value),
        limit_price: parseFloat($("#od-price").value),
        demo_broker_unknown: !!state.flags.unknown,
      }),
    });
    renderGuard(r);
    st.textContent = "";
    await loadPortfolio();
  } catch (e) {
    st.textContent = `失败：${e.message}`;
  }
});

$("#btn-reconcile").addEventListener("click", async () => {
  const st = $("#od-status");
  const last = state.lastIntentId;
  if (!last) return void (st.textContent = "没有可对账的订单");
  try {
    const r = await api(`/v1/paper-orders/${last}/reconcile`, { method: "POST" });
    st.textContent = `对账完成：${r.status}（${r.message}）`;
    await loadPortfolio();
    loadOrders();
  } catch (e) {
    st.textContent = `失败：${e.message}`;
  }
});

function renderGuard(r) {
  const g = r.guard;
  const box = $("#guard-result");
  state.lastIntentId = r.intent.intent_id;
  const checks = (g.checks || [])
    .map(
      (c) =>
        `<li><span class="${c.passed ? "pass-mark" : "fail-mark"}">${c.passed ? "PASS" : "FAIL"}</span> ${esc(c.rule)}：${esc(c.observed_value)}（限 ${esc(c.limit_value)}）${c.reason_code ? ` → ${esc(c.reason_code)}` : ""}</li>`
    )
    .join("");
  box.innerHTML = g.allowed
    ? `<div class="guard-ok"><b>风险检查通过${r.order ? " · 模拟订单已受理" : ""}</b>${(g.messages || []).map((m) => `<br/>${esc(m)}`).join("")}<ul>${checks}</ul></div>`
    : `<div class="guard-no"><b>风险检查未通过</b> · 原因码：${(g.reason_codes || []).map(esc).join("；")}<ul>${checks}</ul></div>`;
  loadOrders();
}

async function loadOrders() {
  if (!state.taskId) return;
  const ev = await api(`/v1/audit/${state.taskId}`);
  const orders = ev.events.filter((e) => e.action.startsWith("order_") || e.action.startsWith("broker_"));
  $("#orders").innerHTML = `<h4>订单与网关事件</h4>` + (orders.length
    ? orders.map((e) => `<div class="order-item"><span class="mono small">${esc(e.action)}</span> · <span class="mono small">${esc(e.object_ref)}</span> · <span class="mono small muted">${fmt(e.timestamp)}</span></div>`).join("")
    : `<span class="muted small">暂无</span>`);
}

$("#btn-audit").addEventListener("click", async () => {
  if (!state.taskId) return;
  const ev = await api(`/v1/audit/${state.taskId}`);
  const blob = new Blob([JSON.stringify(ev, null, 2)], { type: "application/json" });
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = `tracealpha-audit-${state.taskId}.json`;
  a.click();
});

/* 初始化 */
loadPortfolio();

/* Demo 深链：#view=timeline/evidence/pack/paper 直达视图；?autotask=1 自动创建示例任务
   （用于录屏、无头截图和评委分享链接） */
(function deepLink() {
  const params = new URLSearchParams(location.search);
  const hash = new URLSearchParams(location.hash.replace(/^#/, ""));
  const view = hash.get("view");
  const shouldOpenWorkspace = params.get("autotask") === "1" || Boolean(view) || location.hash === "#workspace";
  if (params.get("demo") === "controls") {
    document.querySelectorAll(".demo-branch[hidden]").forEach((control) => control.removeAttribute("hidden"));
  }
  if (shouldOpenWorkspace) showWorkspace(view || "new", false);
  else showHome();
  if (params.get("autotask") === "1" && !state.taskId) {
    $("#btn-create").click();
  }
  if (view && document.querySelector(`#tabs button[data-view="${view}"]`)) {
    state.targetView = view;
    goto(view);
  }
})();
