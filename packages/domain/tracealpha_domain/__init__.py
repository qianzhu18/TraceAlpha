"""TraceAlpha 领域模型：Schema 与不变量（方案 §16.1）。

所有对象使用 Pydantic v2 严格模式；关键不变量：
- ResearchClaim 必须绑定证据与时间（evidence + published_at/available_at）；
- RawDocument / ResearchClaim 原始证据不可静默覆盖（append-only 由 store 保证）；
- DecisionPack 关键结论 100% 绑定 claim_id；
- Approval 携带 snapshot_hash，数据/版本变化后失效；
- PaperOrderIntent 只允许 approved + paper；
- AuditEvent append-only。
"""

from .models import (
    AgentName,
    Approval,
    ApprovalDecision,
    AuditEvent,
    ClaimConflict,
    DecisionPack,
    EvidenceSpan,
    Horizon,
    InjectionFinding,
    OrderStatus,
    PaperOrderIntent,
    PaperOrderResult,
    PlanStep,
    RawDocument,
    ResearchClaim,
    ResearchTask,
    RiskCheck,
    RiskDecision,
    RiskItem,
    Scenario,
    ScenarioKind,
    Signal,
    SnapshotFingerprint,
    SourceTier,
    Stance,
    TaskConstraints,
    TaskStatus,
    TimelineEvent,
    UserConstraintsInput,
    VerificationStatus,
    VerificationResult,
    sha256_of,
    utc_now,
)

__all__ = [
    "AgentName",
    "Approval",
    "ApprovalDecision",
    "AuditEvent",
    "ClaimConflict",
    "DecisionPack",
    "EvidenceSpan",
    "Horizon",
    "InjectionFinding",
    "OrderStatus",
    "PaperOrderIntent",
    "PaperOrderResult",
    "PlanStep",
    "RawDocument",
    "ResearchClaim",
    "ResearchTask",
    "RiskCheck",
    "RiskDecision",
    "RiskItem",
    "Scenario",
    "ScenarioKind",
    "Signal",
    "SnapshotFingerprint",
    "SourceTier",
    "Stance",
    "TaskConstraints",
    "TaskStatus",
    "TimelineEvent",
    "UserConstraintsInput",
    "VerificationStatus",
    "VerificationResult",
    "sha256_of",
    "utc_now",
]
