"""内存状态存储（demo 版；生产为 PostgreSQL 16 + pgvector，§15）。

审计 append-only；证据与 Claim 以内容哈希去重追加（不静默覆盖）。
"""

from __future__ import annotations

import threading
import uuid
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any

from tracealpha_domain import (
    Approval,
    ApprovalDecision,
    AuditEvent,
    ClaimConflict,
    DecisionPack,
    InjectionFinding,
    PaperOrderIntent,
    PaperOrderResult,
    RawDocument,
    ResearchClaim,
    ResearchTask,
    TaskStatus,
    TimelineEvent,
    VerificationResult,
)
from tracealpha_connectors import PortfolioSnapshot, RightsRegistry, load_portfolio_snapshot
from tracealpha_gateway import MockBroker, BrokerMode
from tracealpha_worker import ResearchPipeline, PipelineResult

DEMO_ACCOUNTS = {
    "researcher": {"role": "Researcher", "can_approve": False,
                   "desc": "创建任务、查看证据与报告；不能批准模拟订单"},
    "reviewer": {"role": "Reviewer/Risk", "can_approve": True,
                 "desc": "批准或拒绝 Paper 请求、触发 Kill Switch、查看风险快照"},
    "admin": {"role": "Admin", "can_approve": False,
              "desc": "管理数据源、用户、版本；默认不能替代 Risk 审批"},
}


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class TaskRecord:
    task: ResearchTask
    result: PipelineResult | None = None
    pack: DecisionPack | None = None
    approvals: list[Approval] = field(default_factory=list)
    intents: dict[str, PaperOrderIntent] = field(default_factory=dict)  # intent_id -> intent
    orders: dict[str, PaperOrderResult] = field(default_factory=dict)   # intent_id -> result


class Store:
    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.registry: RightsRegistry = RightsRegistry.load()
        self.portfolio: PortfolioSnapshot = load_portfolio_snapshot()
        self.broker = MockBroker()
        self.pipeline = ResearchPipeline(registry=self.registry)
        self.tasks: dict[str, TaskRecord] = {}
        self.audit: list[AuditEvent] = []
        self._snapshot_of_market: dict[str, dict[str, Any]] = {}

    # ------------------------------------------------------------------
    def emit_audit(self, actor: str, action: str, obj: str, task_id: str | None = None,
                   payload: dict[str, Any] | None = None) -> AuditEvent:
        ev = AuditEvent(
            event_id=f"au-{uuid.uuid4().hex[:12]}",
            task_id=task_id, actor=actor, action=action, object_ref=obj,
            payload=payload or {}, timestamp=_now(),
        )
        with self.lock:
            self.audit.append(ev)
        return ev

    def audit_for_task(self, task_id: str) -> list[AuditEvent]:
        with self.lock:
            return [e for e in self.audit if e.task_id == task_id]

    # ------------------------------------------------------------------
    def create_task(self, user_input) -> TaskRecord:
        task = ResearchTask(
            task_id=f"task-{uuid.uuid4().hex[:8]}",
            instruction=user_input.instruction,
            user_constraints=user_input,
            as_of=_now(),
        )
        record = TaskRecord(task=task)
        with self.lock:
            self.tasks[task.task_id] = record
        self.emit_audit("user:researcher", "task_created", f"{task.task_id}", task_id=task.task_id)
        # 同步执行研究链路（demo：低吞吐，单进程即可；生产为队列+检查点）
        result = self.pipeline.run(task)
        record.result = result
        record.pack = result.pack
        with self.lock:
            for ev in result.audit:
                self.audit.append(ev)
            self._snapshot_of_market[task.task_id] = result.market_snapshot or {}
        if result.pack is None:
            reason = task.blocked_reason or task.followup_question or "pipeline 未产出 Decision Pack"
            self.emit_audit("agent:pipeline", "task_terminal_state", f"{task.task_id}",
                            task_id=task.task_id, payload={"status": task.status.value, "reason": reason})
        else:
            self.emit_audit("agent:pipeline", "task_awaiting_review", f"{task.task_id}",
                            task_id=task.task_id,
                            payload={"snapshot_hash": result.pack.snapshot_hash})
        return record

    # ------------------------------------------------------------------
    def timeline(self, task_id: str) -> list[TimelineEvent]:
        rec = self.tasks[task_id]
        return list(rec.result.timeline) if rec.result else []

    def evidence(self, task_id: str) -> dict[str, Any]:
        rec = self.tasks[task_id]
        if rec.result is None:
            return {"docs": [], "claims": [], "verifications": [], "conflicts": [], "injections": []}
        r = rec.result
        return {
            "docs": [d.model_dump(mode="json") for d in r.docs],
            "claims": [c.model_dump(mode="json") for c in r.claims],
            "verifications": [v.model_dump(mode="json") for v in r.verifications],
            "conflicts": [c.model_dump(mode="json") for c in r.conflicts],
            "injections": [f.model_dump(mode="json") for f in r.injection_findings],
        }

    def decision_pack(self, task_id: str) -> DecisionPack | None:
        return self.tasks[task_id].pack

    # ------------------------------------------------------------------
    def decide(self, task_id: str, reviewer_id: str, decision: ApprovalDecision,
               note: str = "") -> Approval:
        rec = self.tasks[task_id]
        if rec.pack is None:
            raise ValueError("task 没有 Decision Pack，无法审批")
        if rec.task.status not in (TaskStatus.AWAITING_REVIEW, TaskStatus.REVISION_REQUESTED):
            raise ValueError(f"当前状态 {rec.task.status.value} 不可审批")
        approval = Approval(
            approval_id=f"appr-{uuid.uuid4().hex[:8]}",
            task_id=task_id,
            reviewer_id=reviewer_id,
            decision=decision,
            snapshot_hash=rec.pack.snapshot_hash,
            note=note,
        )
        with self.lock:
            rec.approvals.append(approval)
        if decision == ApprovalDecision.APPROVED:
            rec.task.status = TaskStatus.APPROVED
        elif decision == ApprovalDecision.REJECTED:
            rec.task.status = TaskStatus.REJECTED
        else:
            rec.task.status = TaskStatus.REVISION_REQUESTED
        rec.task.updated_at = _now()
        self.emit_audit(f"reviewer:{reviewer_id}", f"approval_{decision.value}",
                        f"{task_id}/approvals/{approval.approval_id}", task_id=task_id,
                        payload={"snapshot_hash": approval.snapshot_hash, "note": note})
        return approval

    def invalidate_approvals(self, task_id: str, reason: str) -> int:
        rec = self.tasks[task_id]
        count = 0
        for a in rec.approvals:
            if a.decision == ApprovalDecision.APPROVED and not a.invalidated:
                a.invalidated = True
                a.invalidated_reason = reason
                count += 1
        if count:
            self.emit_audit("system", "approvals_invalidated", f"{task_id}/approvals",
                            task_id=task_id, payload={"reason": reason, "count": count})
        return count

    # ------------------------------------------------------------------
    def create_order_intent(self, task_id: str, approval_id: str, qty: float,
                            limit_price: float, idempotency_key: str | None = None,
                            ticker: str = "CRM", action: str = "BUY") -> PaperOrderIntent:
        rec = self.tasks[task_id]
        key = idempotency_key or f"{task_id}:{approval_id}:{qty}@{limit_price}"
        intent = PaperOrderIntent(
            intent_id=f"poi-{uuid.uuid4().hex[:8]}",
            task_id=task_id,
            approval_id=approval_id,
            idempotency_key=key,
            qty=qty,
            limit_price=limit_price,
            ticker=ticker,
            action=action,  # type: ignore[arg-type]
        )
        with self.lock:
            rec.intents[intent.intent_id] = intent
        self.emit_audit("user:researcher", "order_intent_created",
                        f"{task_id}/orders/{intent.intent_id}", task_id=task_id,
                        payload={"qty": qty, "limit_price": limit_price, "key": key})
        return intent

    def market_snapshot_of(self, task_id: str) -> dict[str, Any]:
        return self._snapshot_of_market.get(task_id, {})

    def record_order(self, task_id: str, result: PaperOrderResult) -> None:
        rec = self.tasks[task_id]
        rec.orders[result.intent_id] = result
        with self.lock:
            for ev in self.broker.audit:
                self.audit.append(ev)
            self.broker.audit.clear()
        if result.status.value in ("FILLED", "CANCELLED"):
            rec.task.status = TaskStatus.COMPLETED if result.status.value == "FILLED" else rec.task.status
            rec.task.updated_at = _now()


store = Store()
