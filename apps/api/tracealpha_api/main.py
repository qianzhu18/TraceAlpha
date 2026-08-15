"""FastAPI 控制面（方案 §16.2 关键 API + demo 辅助端点）。

§16.2 契约：
  POST /v1/tasks                              创建研究任务并执行主链路
  GET  /v1/tasks/{task_id}/timeline           Agent/工具时间线
  GET  /v1/tasks/{task_id}/evidence           证据账本（原文/URL/时间/分级）
  GET  /v1/tasks/{task_id}/decision-pack      决策包
  POST /v1/tasks/{task_id}/approve            人工批准/拒绝/退回
  POST /v1/tasks/{task_id}/request-revision   退回补充
  POST /v1/paper-orders                       提交模拟订单（guard→broker）
  GET  /v1/paper-orders/{intent_id}           查询订单状态
  POST /v1/skills/validate                    Skill manifest 校验
  GET  /v1/audit/{task_id}                    任务审计导出

角色（§14.2）：X-Demo-Role: researcher|reviewer|admin；
批准动作仅 reviewer 可执行（Researcher/Admin 不能替代 Risk 审批）。
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re

from fastapi import FastAPI, Header, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

import bootstrap  # noqa: F401  (sys.path: repo root + packages)

from tracealpha_domain import (
    ApprovalDecision,
    OrderStatus,
    UserConstraintsInput,
)
from tracealpha_skills import SkillValidator, load_example_skills
from tracealpha_gateway import PolicyGuard, BrokerMode, MockBroker, RISK_LIMITS
from tracealpha_connectors import load_portfolio_snapshot

from .store import DEMO_ACCOUNTS, store

STATIC_DIR = Path(__file__).resolve().parent / "static"
SCREENSHOTS_DIR = Path(__file__).resolve().parents[3] / "docs" / "screenshots"

app = FastAPI(
    title="TraceAlpha control-plane (demo)",
    version="0.1.0",
    description="可追溯股票投研与决策支持 Agent —— 无界应用 · 赛题三：AI+金融。Paper-only。",
)


# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------

def _require_role(x_demo_role: str | None, allowed: tuple[str, ...]) -> str:
    role = (x_demo_role or "researcher").lower()
    if role not in DEMO_ACCOUNTS:
        raise HTTPException(400, f"未知角色 {role}；可选：{list(DEMO_ACCOUNTS)}")
    if role not in allowed:
        raise HTTPException(403, f"角色 {role} 无权执行该动作（需 {allowed}）")
    return role


def _get_record(task_id: str):
    rec = store.tasks.get(task_id)
    if rec is None:
        raise HTTPException(404, f"task {task_id} 不存在")
    return rec


def _atr_pct_of(task_id: str) -> float:
    snap = store.market_snapshot_of(task_id)
    features = snap.get("features") or {}
    return float(features.get("atr_pct", 2.8))


def _market_as_of(task_id: str) -> datetime:
    snap = store.market_snapshot_of(task_id)
    raw = snap.get("as_of")
    if raw:
        return datetime.fromisoformat(raw)
    return datetime.now(timezone.utc)


# ---------------------------------------------------------------------------
# §16.2 API
# ---------------------------------------------------------------------------

class TaskCreateResponse(BaseModel):
    task_id: str
    status: str
    followup_question: str | None = None
    blocked_reason: str | None = None


@app.post("/v1/tasks", response_model=TaskCreateResponse)
def create_task(payload: UserConstraintsInput, x_demo_role: str | None = Header(default=None)):
    _require_role(x_demo_role, ("researcher", "reviewer", "admin"))
    ticker = payload.ticker.strip().upper()
    supported_terms = {
        "CRM", "AI", "ARR", "ATR", "BASE", "BEAR", "BULL", "CFO", "CIO", "CRPO",
        "DMA", "FY", "GAAP", "RPO", "RSI", "SEC", "SPY", "USD",
    }
    instruction_symbols = re.findall(r"\b[A-Z]{2,6}\b", payload.instruction.upper())
    unsupported = next((symbol for symbol in instruction_symbols if symbol not in supported_terms), None)
    if ticker != "CRM" or unsupported:
        requested = unsupported or ticker
        raise HTTPException(422, f"当前公开原型仅开放 CRM 合成样例，暂不支持 {requested}。")
    payload.ticker = "CRM"
    rec = store.create_task(payload)
    t = rec.task
    return TaskCreateResponse(
        task_id=t.task_id,
        status=t.status.value,
        followup_question=t.followup_question,
        blocked_reason=t.blocked_reason,
    )


@app.get("/v1/tasks")
def list_tasks():
    return [
        {
            "task_id": t.task.task_id,
            "status": t.task.status.value,
            "ticker": t.task.user_constraints.ticker,
            "created_at": t.task.created_at.isoformat(),
            "pack_ready": t.pack is not None,
        }
        for t in store.tasks.values()
    ]


@app.get("/v1/tasks/{task_id}")
def get_task(task_id: str):
    rec = _get_record(task_id)
    t = rec.task
    return {
        "task_id": t.task_id,
        "instruction": t.instruction,
        "status": t.status.value,
        "plan_version": t.plan_version,
        "plan": [p.model_dump(mode="json") for p in t.plan],
        "constraints": t.constraints.model_dump(mode="json") if t.constraints else None,
        "followup_question": t.followup_question,
        "blocked_reason": t.blocked_reason,
        "as_of": t.as_of.isoformat(),
        "created_at": t.created_at.isoformat(),
        "updated_at": t.updated_at.isoformat(),
    }


@app.get("/v1/tasks/{task_id}/timeline")
def task_timeline(task_id: str):
    _get_record(task_id)
    events = [e.model_dump(mode="json") for e in store.timeline(task_id)]
    return {"task_id": task_id, "count": len(events), "events": events}


@app.get("/v1/tasks/{task_id}/evidence")
def task_evidence(task_id: str):
    _get_record(task_id)
    return {"task_id": task_id, **store.evidence(task_id)}


@app.get("/v1/tasks/{task_id}/decision-pack")
def task_decision_pack(task_id: str):
    rec = _get_record(task_id)
    if rec.pack is None:
        raise HTTPException(409, f"Decision Pack 未生成：{rec.task.blocked_reason or rec.task.followup_question or rec.task.status.value}")
    return rec.pack.model_dump(mode="json")


class ApproveRequest(BaseModel):
    reviewer_id: str = Field(min_length=1)
    decision: str = Field(pattern="^(approved|rejected|revision)$")
    note: str = ""


@app.post("/v1/tasks/{task_id}/approve")
def approve(task_id: str, payload: ApproveRequest, x_demo_role: str | None = Header(default=None)):
    _require_role(x_demo_role, ("reviewer",))
    rec = _get_record(task_id)
    try:
        approval = store.decide(task_id, payload.reviewer_id, ApprovalDecision(payload.decision), payload.note)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    return approval.model_dump(mode="json")


class RevisionRequest(BaseModel):
    reviewer_id: str = Field(min_length=1)
    note: str = ""


@app.post("/v1/tasks/{task_id}/request-revision")
def request_revision(task_id: str, payload: RevisionRequest,
                     x_demo_role: str | None = Header(default=None)):
    _require_role(x_demo_role, ("reviewer", "researcher"))
    rec = _get_record(task_id)
    try:
        approval = store.decide(task_id, payload.reviewer_id, ApprovalDecision.REVISION, payload.note)
    except ValueError as exc:
        raise HTTPException(409, str(exc))
    return approval.model_dump(mode="json")


# ---------------------------------------------------------------------------
# Paper orders（guard → broker）
# ---------------------------------------------------------------------------

class PaperOrderRequest(BaseModel):
    task_id: str
    approval_id: str
    qty: float = Field(gt=0)
    limit_price: float = Field(gt=0)
    ticker: str = "CRM"
    action: str = Field(default="BUY", pattern="^(BUY|SELL)$")
    idempotency_key: str | None = None
    demo_broker_unknown: bool = False   # 演示 UNKNOWN 分支（仅 demo）


@app.post("/v1/paper-orders")
def submit_paper_order(payload: PaperOrderRequest,
                       x_demo_role: str | None = Header(default=None)):
    _require_role(x_demo_role, ("researcher", "reviewer"))
    rec = _get_record(payload.task_id)
    if rec.pack is None:
        raise HTTPException(409, "没有 Decision Pack；被 stale gate 拦截的任务不能下单")

    intent = store.create_order_intent(
        payload.task_id, payload.approval_id, payload.qty, payload.limit_price,
        idempotency_key=payload.idempotency_key, ticker=payload.ticker, action=payload.action,
    )

    # 人工确认门 + 风险阈值（确定性 Policy Guard）
    guard = PolicyGuard(store.portfolio, {a.approval_id: a for a in rec.approvals},
                        {payload.task_id: rec.pack}, store._snapshot_of_market)
    approval_errors = guard.check_approval(payload.task_id, payload.approval_id)
    if approval_errors:
        intent.status = OrderStatus.REJECTED_GATEWAY
        intent.rejection_reasons = approval_errors
        store.emit_audit("system:policy_guard", "order_rejected_no_valid_approval",
                         f"{payload.task_id}/orders/{intent.intent_id}", task_id=payload.task_id,
                         payload={"errors": approval_errors})
        return {"intent": intent.model_dump(mode="json"), "order": None,
                "guard": {"allowed": False, "reason_codes": approval_errors, "checks": []}}

    verdict = guard.evaluate_order(
        intent, atr_pct=_atr_pct_of(payload.task_id),
        market_as_of=_market_as_of(payload.task_id),
    )
    if not verdict.allowed:
        intent.status = OrderStatus.REJECTED_GATEWAY
        intent.rejection_reasons = verdict.reason_codes
        store.emit_audit("system:policy_guard", "order_rejected_risk",
                         f"{payload.task_id}/orders/{intent.intent_id}", task_id=payload.task_id,
                         payload={"reason_codes": verdict.reason_codes})
        return {"intent": intent.model_dump(mode="json"), "order": None,
                "guard": {"allowed": False, "reason_codes": verdict.reason_codes,
                          "checks": [c.model_dump(mode="json") for c in verdict.checks]}}

    if verdict.adjusted_qty is not None:
        intent.qty = verdict.adjusted_qty

    # broker 模式（demo 分支）
    store.broker.mode = BrokerMode.FORCE_UNKNOWN if payload.demo_broker_unknown else BrokerMode.NORMAL
    result = store.broker.submit(intent, audit_task_id=payload.task_id)
    store.record_order(payload.task_id, result)
    store.emit_audit("system:paper_gateway", "order_submitted",
                     f"{payload.task_id}/orders/{intent.intent_id}", task_id=payload.task_id,
                     payload={"status": result.status.value, "qty": intent.qty})
    return {
        "intent": intent.model_dump(mode="json"),
        "order": result.model_dump(mode="json"),
        "guard": {"allowed": True, "reason_codes": [],
                  "checks": [c.model_dump(mode="json") for c in verdict.checks],
                  "messages": verdict.messages},
    }


@app.get("/v1/paper-orders/{intent_id}")
def get_paper_order(intent_id: str):
    for rec in store.tasks.values():
        if intent_id in rec.intents:
            order = rec.orders.get(intent_id)
            return {
                "intent": rec.intents[intent_id].model_dump(mode="json"),
                "order": order.model_dump(mode="json") if order else None,
            }
    raise HTTPException(404, f"order intent {intent_id} 不存在")


@app.post("/v1/paper-orders/{intent_id}/reconcile")
def reconcile_paper_order(intent_id: str, x_demo_role: str | None = Header(default=None)):
    _require_role(x_demo_role, ("reviewer", "admin"))
    for rec in store.tasks.values():
        if intent_id in rec.intents:
            result = store.broker.reconcile(intent_id, audit_task_id=rec.task.task_id)
            store.record_order(rec.task.task_id, result)
            return result.model_dump(mode="json")
    raise HTTPException(404, f"order intent {intent_id} 不存在")


# ---------------------------------------------------------------------------
# Skills / Rights / Portfolio / Audit / Demo
# ---------------------------------------------------------------------------

class SkillValidateRequest(BaseModel):
    manifest: dict


@app.post("/v1/skills/validate")
def skills_validate(payload: SkillValidateRequest):
    validator = SkillValidator()
    errors = validator.validate_manifest(payload.manifest, store.registry)
    return {"valid": not errors, "errors": errors}


@app.get("/v1/skills")
def skills_list():
    return [m.model_dump(mode="json") for m in load_example_skills()]


@app.get("/v1/rights")
def rights_registry():
    return store.registry.all_sources()


@app.get("/v1/portfolio")
def portfolio():
    p = store.portfolio
    return {
        **p.model_dump(mode="json"),
        "total_exposure_pct": p.total_exposure_pct,
        "software_sector_pct": p.sector_weight("Software - Applications"),
        "risk_limits": RISK_LIMITS,
        "fills": store.broker.fills_log,
    }


@app.get("/v1/audit/{task_id}")
def audit_export(task_id: str):
    _get_record(task_id)
    events = store.audit_for_task(task_id)
    return {"task_id": task_id, "count": len(events),
            "events": [e.model_dump(mode="json") for e in events]}


@app.get("/v1/demo/reset")
def demo_reset():
    """重置 demo 状态（演示复盘用）。"""
    store.tasks.clear()
    store.audit.clear()
    store.broker = MockBroker()
    store.portfolio = load_portfolio_snapshot()
    return {"ok": True, "tasks": 0}


@app.get("/healthz")
def healthz():
    return {"ok": True, "service": "tracealpha-control-plane", "mode": "paper-only-demo"}


# ---------------------------------------------------------------------------
# 静态 Web 工作台（html=True: "/" 自动返回 index.html）
# ---------------------------------------------------------------------------

app.mount("/assets", StaticFiles(directory=str(SCREENSHOTS_DIR)), name="assets")
app.mount("/", StaticFiles(directory=str(STATIC_DIR), html=True), name="static")
