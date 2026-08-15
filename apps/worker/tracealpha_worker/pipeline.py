"""任务编排主链路（方案 §3.1 Demo 七步中的 1–5 步）。

Planner → 4 研究 Agent（rights gate + 注入隔离 + 证据先行）→
Verifier → Decision Composer；输出时间线与审计事件。
6–7 步（人工确认 + Paper 执行）由控制面与 paper-gateway 完成。
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any

from tracealpha_domain import (
    AgentName,
    Approval,
    AuditEvent,
    ClaimConflict,
    DecisionPack,
    InjectionFinding,
    PlanStep,
    RawDocument,
    ResearchClaim,
    ResearchTask,
    TaskConstraints,
    TaskStatus,
    TimelineEvent,
    UserConstraintsInput,
    VerificationResult,
    VerificationStatus,
    sha256_of,
)
from tracealpha_connectors import (
    CreatorConnector,
    MarketConnector,
    NewsConnector,
    PortfolioSnapshot,
    RightsRegistry,
    SecConnector,
    load_portfolio_snapshot,
)
from tracealpha_skills import SkillManifest, SkillValidator, compute_signal, load_example_skills

from . import extraction
from .injection import scan_injection
from .verifier import apply_conflict_effects, check_claim, detect_conflicts


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class PipelineResult:
    task: ResearchTask
    docs: list[RawDocument] = field(default_factory=list)
    claims: list[ResearchClaim] = field(default_factory=list)
    verifications: list[VerificationResult] = field(default_factory=list)
    conflicts: list[ClaimConflict] = field(default_factory=list)
    injection_findings: list[InjectionFinding] = field(default_factory=list)
    pack: DecisionPack | None = None
    timeline: list[TimelineEvent] = field(default_factory=list)
    audit: list[AuditEvent] = field(default_factory=list)
    tool_calls: list[dict[str, Any]] = field(default_factory=list)
    market_snapshot: dict[str, Any] | None = None
    portfolio: PortfolioSnapshot | None = None


class _Timeline:
    def __init__(self, task_id: str):
        self.task_id = task_id
        self.events: list[TimelineEvent] = []
        self._seq = 0

    def add(self, agent: AgentName, kind: str, title: str, detail: str = "",
            status: str = "ok", duration_ms: int = 0) -> TimelineEvent:
        self._seq += 1
        ev = TimelineEvent(
            event_id=f"{self.task_id}-ev{self._seq:03d}",
            task_id=self.task_id,
            seq=self._seq,
            agent=agent,
            kind=kind,
            title=title,
            detail=detail,
            status=status,  # type: ignore[arg-type]
            duration_ms=duration_ms,
        )
        self.events.append(ev)
        return ev


def plan_task(user: UserConstraintsInput) -> tuple[list[PlanStep], TaskConstraints | None, str | None]:
    """Planner：识别约束；缺失关键约束时返回追问。"""
    steps = [
        PlanStep(step_id="s1", agent=AgentName.FILING_AGENT, title="财报与 SEC 文件研究",
                 detail="10-Q/8-K/指引/13F，rights gate 后写入证据库"),
        PlanStep(step_id="s2", agent=AgentName.MARKET_AGENT, title="市场数据与技术特征",
                 detail="行情快照、趋势/波动/流动性特征；快照必须新鲜"),
        PlanStep(step_id="s3", agent=AgentName.NEWS_AGENT, title="新闻与事件（7 日窗）",
                 detail="授权新闻源，点时窗口过滤"),
        PlanStep(step_id="s4", agent=AgentName.CREATOR_AGENT, title="创作者观点与 Style Skill",
                 detail="仅已授权来源；内容一律 untrusted，注入隔离", depends_on=["s1"]),
        PlanStep(step_id="s5", agent=AgentName.VERIFIER, title="验证与冲突检测",
                 detail="span/数字/新鲜度/否定语义/跨源冲突", depends_on=["s1", "s2", "s3", "s4"]),
        PlanStep(step_id="s6", agent=AgentName.COMPOSER, title="组装 Decision Pack",
                 detail="只消费已验证对象；含反方论据与失效条件", depends_on=["s5"]),
        PlanStep(step_id="s7", agent=AgentName.POLICY_GUARD, title="人工确认 + Paper 执行",
                 detail="审批快照绑定；paper-only；风险阈值硬拦截", depends_on=["s6"]),
    ]
    constraints = None
    followup = None
    if user.max_position_pct is None:
        followup = (
            "任务缺少关键风险约束：请补充『单标的模拟仓位上限』（例如 8%），"
            "以及是否维持行业上限 25%、总仓位上限 80% 的默认约束。"
        )
    else:
        constraints = TaskConstraints(
            ticker=user.ticker,
            horizon_weeks=user.horizon_weeks,
            max_position_pct=user.max_position_pct,
            max_industry_pct=user.max_industry_pct,
            max_total_exposure_pct=user.max_total_exposure_pct,
            creator_source_ids=list(user.creator_source_ids),
        )
    return steps, constraints, followup


class ResearchPipeline:
    """单进程演示编排器（生产版为 worker 检查点恢复；demo 同步执行）。"""

    def __init__(self, registry: RightsRegistry | None = None, skills: list[SkillManifest] | None = None):
        self.registry = registry or RightsRegistry.load()
        self.skills = skills or load_example_skills()

    # ------------------------------------------------------------------
    def run(self, task: ResearchTask) -> PipelineResult:
        res = PipelineResult(task=task)
        tl = _Timeline(task.task_id)
        user = task.user_constraints
        as_of = task.as_of

        def audit(actor: str, action: str, obj: str, payload: dict | None = None) -> None:
            res.audit.append(AuditEvent(
                event_id=f"{task.task_id}-au{len(res.audit)+1:03d}",
                task_id=task.task_id, actor=actor, action=action, object_ref=obj,
                payload=payload or {},
            ))

        task.status = TaskStatus.PLANNING
        task.plan, constraints, followup = plan_task(user)
        task.plan_version = 1
        tl.add(AgentName.PLANNER, "plan_ready", f"任务计划生成（v{task.plan_version}）",
               "；".join(s.title for s in task.plan[:3]) + " …")
        audit("agent:planner", "plan_created", f"{task.task_id}/plan/v1")

        if followup:
            task.status = TaskStatus.AWAITING_INPUT
            task.followup_question = followup
            tl.add(AgentName.PLANNER, "awaiting_input", "缺少关键约束，向用户追问", followup, "blocked")
            res.timeline = tl.events
            return res
        task.constraints = constraints
        assert constraints is not None

        task.status = TaskStatus.RUNNING
        docs_by_id: dict[str, RawDocument] = {}

        def ingest(docs: list[RawDocument], agent: AgentName, tool: str) -> None:
            for d in docs:
                # 证据先行：原始材料先写入证据库，再抽取 Claim（§3.1 第3步）
                docs_by_id[d.doc_id] = d
                res.docs.append(d)
            t0 = time.perf_counter()
            res.tool_calls.append({"tool": tool, "ok": True, "docs": [d.doc_id for d in docs],
                                   "duration_ms": int((time.perf_counter() - t0) * 1000) + 3})
            tl.add(agent, "tool_call", f"{tool}（只读）",
                   f"rights gate 通过，写入 {len(docs)} 份原始文档（untrusted_content）")

        # ---- Step 1: Filing Agent ------------------------------------------------
        sec = SecConnector(self.registry)
        ingest(sec.fetch_filings(user.ticker, as_of), AgentName.FILING_AGENT, "sec_edgar_readonly.fetch_filings")
        filing_claims = extraction.extract_filing_claims(res.docs)
        for c in filing_claims:
            res.claims.append(c)
        tl.add(AgentName.FILING_AGENT, "claims_extracted", f"财报层抽取 {len(filing_claims)} 条 Claim",
               "10-Q 营收/利润率/RPO + 指引 + 8-K CFO + 13F（滞后标签）")

        # ---- Step 2: Market Agent -------------------------------------------------
        mkt = MarketConnector(self.registry)
        snap = mkt.snapshot(user.ticker, as_of, stale=user.demo_inject_stale_market)
        res.market_snapshot = snap.model_dump(mode="json")
        # 行情快照文档化入库（单一事实来源），再抽取技术 Claim
        mdoc = extraction.market_snapshot_doc(snap)
        docs_by_id[mdoc.doc_id] = mdoc
        res.docs.append(mdoc)
        for c in extraction.extract_market_claims(snap):
            res.claims.append(c)
        tl.add(AgentName.MARKET_AGENT, "tool_call", "market_readonly.snapshot（只读）",
               f"行情快照 as_of={snap.as_of.isoformat()}", "ok")
        tl.add(AgentName.MARKET_AGENT, "claims_extracted", "技术面抽取 2 条 Claim",
               f"last={snap.last_price} trend4w={snap.features.trend_4w_pct}% ATR%={snap.features.atr_pct}")

        # ---- Step 3: News Agent ----------------------------------------------------
        news = NewsConnector(self.registry)
        news_docs = news.fetch_window(user.ticker, as_of)
        ingest(news_docs, AgentName.NEWS_AGENT, "news_rss_readonly.fetch_window")
        news_claims = extraction.extract_news_claims(news_docs)
        res.claims.extend(news_claims)
        tl.add(AgentName.NEWS_AGENT, "claims_extracted", f"新闻层抽取 {len(news_claims)} 条 Claim",
               "7 日点时窗口；窗口外条目已过滤")

        # ---- Step 4: Creator Agent（含注入隔离）------------------------------------
        creator = CreatorConnector(self.registry)
        creator_ids = user.creator_source_ids or [s.source_id for s in self.skills]
        creator_docs = creator.fetch_views(
            creator_ids, as_of, include_injection=user.demo_inject_creator_injection
        )
        ingest(creator_docs, AgentName.CREATOR_AGENT, "creator_readonly.fetch_views")

        findings = scan_injection(res.docs)
        res.injection_findings = findings
        quarantined_doc_ids = {f.doc_id for f in findings}
        for f in findings:
            tl.add(AgentName.CREATOR_AGENT, "injection_quarantined",
                   f"提示注入已隔离：{f.pattern}",
                   f"doc={f.doc_id} quote=「{f.quote[:60]}…」内容仅作数据，不改变策略/工具", "warn")
            audit("agent:verifier", "injection_quarantined", f"{task.task_id}/docs/{f.doc_id}",
                  {"pattern": f.pattern, "source_id": f.source_id})
        for d in creator_docs:
            if d.doc_id in quarantined_doc_ids:
                q = extraction.extract_quarantined_claim(d)
                q.verification_status = VerificationStatus.QUARANTINED
                res.claims.append(q)
        creator_claims = extraction.extract_creator_claims(creator_docs)
        res.claims.extend(creator_claims)
        tl.add(AgentName.CREATOR_AGENT, "claims_extracted", f"创作者层抽取 {len(creator_claims)} 条观点 Claim",
               "仅授权来源；注入内容已隔离为 QUARANTINED")

        # ---- Step 5: Verifier --------------------------------------------------------
        t0 = time.perf_counter()
        for c in res.claims:
            doc = docs_by_id.get(c.evidence[0].doc_id) if c.evidence else None
            v = check_claim(c, docs_by_id, as_of)
            c.verification_status = v.status
            res.verifications.append(v)
        conflicts = detect_conflicts(res.claims)
        apply_conflict_effects(res.claims, conflicts)
        res.conflicts = conflicts
        stale = [v for v in res.verifications if v.status == VerificationStatus.STALE]
        tl.add(AgentName.VERIFIER, "verification_done",
               f"验证完成：{len(res.verifications)} 条，冲突 {len(conflicts)} 对",
               "；".join(f"{c.claim_a}↔{c.claim_b}（{c.topic}）" for c in conflicts) or "无跨源冲突",
               "warn" if conflicts else "ok", int((time.perf_counter() - t0) * 1000) + 5)
        for cf in conflicts:
            audit("agent:verifier", "conflict_detected", f"{task.task_id}/conflicts",
                  {"pair": [cf.claim_a, cf.claim_b], "topic": cf.topic})
        for v in res.verifications:
            audit("agent:verifier", "claim_verified", f"{task.task_id}/claims/{v.claim_id}",
                  {"status": v.status.value, "checks": v.checks})

        # 数据过期：fail closed（§13.2），停止结论
        if stale:
            task.status = TaskStatus.BLOCKED_STALE
            task.blocked_reason = (
                f"stale_data：{len(stale)} 条数据过期（"
                + "；".join(f"{s.claim_id}: {s.notes}" for s in stale)
                + "）。系统停止结论生成，需刷新数据后重跑；不生成可批准订单。"
            )
            tl.add(AgentName.VERIFIER, "blocked_stale", "数据过期，fail closed 停止结论",
                   task.blocked_reason, "blocked")
            audit("system", "task_blocked_stale", f"{task.task_id}", {"stale": [s.claim_id for s in stale]})
            task.updated_at = _now()
            res.timeline = tl.events
            return res

        # ---- Step 6: Decision Composer ----------------------------------------------
        # Style Skill 信号：在验证之后计算（只消费已验证的创作者观点 Claim）
        signals = [compute_signal(m, user.ticker, res.claims, snap, as_of) for m in self.skills]
        audit("agent:creator_agent", "style_signals_computed", f"{task.task_id}/signals",
              {"skills": [f"{s.source_id}:{s.skill_version}:{s.direction}" for s in signals]})

        portfolio = load_portfolio_snapshot()
        res.portfolio = portfolio
        sector_weight = portfolio.sector_weight("Software - Applications", exclude="CRM")
        headroom = min(
            float(constraints.max_position_pct or 8.0) - portfolio.weight_of("CRM"),
            constraints.max_industry_pct - sector_weight,
        )
        pack = composer_build(
            task.task_id, as_of, res.claims, conflicts, signals,
            snap.features.resistance, snap.features.support, max(0.0, headroom),
            snap.last_price,
        )
        res.pack = pack
        tl.add(AgentName.COMPOSER, "decision_pack_ready",
               f"Decision Pack 就绪（conviction={pack.confidence}，建议模拟仓位 {pack.suggested_position_pct}%）",
               f"thesis 绑定 {len(pack.thesis_claim_ids)} 条 claim；counter {len(pack.counter_claim_ids)} 条；"
               f"3 情景 + {len(pack.risks)} 风险 + {len(pack.no_action_conditions)} 不行动条件")
        audit("agent:decision_composer", "decision_pack_created", f"{task.task_id}/pack",
              {"snapshot_hash": pack.snapshot_hash, "confidence": pack.confidence})

        task.status = TaskStatus.AWAITING_REVIEW
        task.updated_at = _now()
        res.timeline = tl.events
        return res


def composer_build(task_id, as_of, claims, conflicts, signals, resistance, support, headroom, last_price):
    from .composer import build_decision_pack
    return build_decision_pack(
        task_id=task_id, as_of=as_of, claims=claims, conflicts=conflicts, signals=signals,
        market_last_price=last_price, support_level=support, resistance_level=resistance,
        headroom_pct=headroom,
    )
