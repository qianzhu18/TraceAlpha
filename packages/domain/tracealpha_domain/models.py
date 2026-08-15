"""TraceAlpha 领域对象（方案 §16.1 领域对象表 + §10.1 ResearchClaim Schema）。

时间语义遵循点时原则（§9.2）：
- published_at  来源发布时间
- available_at  该信息实际可获得的时间（例如 13F 滞后 45 天）
- retrieved_at  系统抓取时间
回测与结论只能消费 as_of 时刻已经 available 的数据。
"""

from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Literal, Optional

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


# ---------------------------------------------------------------------------
# 枚举
# ---------------------------------------------------------------------------

class TaskStatus(str, Enum):
    CREATED = "created"
    PLANNING = "planning"
    RUNNING = "running"
    AWAITING_INPUT = "awaiting_input"      # 缺关键约束，追问用户
    BLOCKED_STALE = "blocked_stale_data"   # 数据过期，fail closed
    AWAITING_REVIEW = "awaiting_review"    # Decision Pack 等人工确认
    REVISION_REQUESTED = "revision_requested"
    APPROVED = "approved"
    SUBMITTED = "submitted"
    COMPLETED = "completed"
    REJECTED = "rejected"
    FAILED = "failed"


class Stance(str, Enum):
    SUPPORT = "support"
    OPPOSE = "oppose"
    NEUTRAL = "neutral"


class Horizon(str, Enum):
    DAYS = "days"
    WEEKS = "weeks"
    MONTHS = "months"


class SourceTier(str, Enum):
    """来源分级：同一事实优先监管文件与公司原文（§10.2）。"""
    REGULATORY = "regulatory"    # SEC 文件
    COMPANY = "company"          # 公司 IR / 指引原文
    MARKET = "market"            # 行情与基本面供应商
    NEWS = "news"                # 授权新闻 / 公开 RSS
    CREATOR = "creator"          # 已授权创作者内容（解释性线索，不覆盖权威来源）
    UNKNOWN = "unknown"


class VerificationStatus(str, Enum):
    UNVERIFIED = "unverified"
    VERIFIED = "verified"
    CONFLICT = "conflict"            # 跨源冲突，需人工判断
    STALE = "stale"                  # 数据过期
    QUARANTINED = "quarantined"      # 提示注入隔离，只作为数据
    INSUFFICIENT = "insufficient"    # 证据不足，abstain


class AgentName(str, Enum):
    PLANNER = "planner"
    FILING_AGENT = "filing_agent"
    MARKET_AGENT = "market_agent"
    NEWS_AGENT = "news_agent"
    CREATOR_AGENT = "creator_agent"
    VERIFIER = "verifier"
    COMPOSER = "decision_composer"
    POLICY_GUARD = "policy_guard"
    PAPER_GATEWAY = "paper_gateway"


class RiskDecision(str, Enum):
    PASS = "PASS"
    SHRINK = "SHRINK"    # 超限缩量
    REJECT = "REJECT"    # 超限拒绝，保留原因码


class OrderStatus(str, Enum):
    CREATED = "CREATED"
    REJECTED_GATEWAY = "REJECTED_GATEWAY"
    SUBMITTED = "SUBMITTED"
    FILLED = "FILLED"
    UNKNOWN = "UNKNOWN"      # 会话断开：先对账再决定是否重试
    CANCELLED = "CANCELLED"


class ApprovalDecision(str, Enum):
    APPROVED = "approved"
    REJECTED = "rejected"
    REVISION = "revision"


class ScenarioKind(str, Enum):
    BULL = "bull"
    BASE = "base"
    BEAR = "bear"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def sha256_of(payload: Any) -> str:
    canonical = json.dumps(payload, ensure_ascii=False, sort_keys=True, default=str)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


# ---------------------------------------------------------------------------
# 任务与计划
# ---------------------------------------------------------------------------

class UserConstraintsInput(StrictModel):
    """用户自然语言任务 + 结构化约束（§3.1 样例输入）。"""

    instruction: str = Field(..., description="自然语言研究任务")
    ticker: str = Field(..., min_length=1, max_length=12)
    horizon_weeks: tuple[float, float] = Field((2.0, 4.0), description="持有周期区间（周）")
    max_position_pct: Optional[float] = Field(
        None, ge=0, le=100, description="单标的模拟仓位上限（%），缺失时系统必须追问"
    )
    max_industry_pct: float = Field(25.0, ge=0, le=100)
    max_total_exposure_pct: float = Field(80.0, ge=0, le=100)
    creator_source_ids: list[str] = Field(default_factory=list, description="关注且已授权的 Creator Skill")
    # 演示失败分支开关（§3.2 必演失败分支）
    demo_inject_stale_market: bool = Field(False, description="演示：行情数据过期分支")
    demo_inject_creator_injection: bool = Field(False, description="演示：创作者内容提示注入分支")
    demo_broker_unknown: bool = Field(False, description="演示：Paper 会话断开 UNKNOWN 分支")
    demo_force_oversized_position: bool = Field(False, description="演示：超过模拟风险阈值分支")


class TaskConstraints(StrictModel):
    """识别后的结构化约束（Planner 输出）。"""

    ticker: str
    horizon_weeks: tuple[float, float]
    max_position_pct: Optional[float]
    max_industry_pct: float
    max_total_exposure_pct: float
    creator_source_ids: list[str]
    forbidden: list[str] = Field(default_factory=lambda: ["实盘交易", "保证性收益表述"])


class PlanStep(StrictModel):
    step_id: str
    agent: AgentName
    title: str
    detail: str = ""
    depends_on: list[str] = Field(default_factory=list)


class ResearchTask(StrictModel):
    task_id: str
    instruction: str
    user_constraints: UserConstraintsInput
    constraints: Optional[TaskConstraints] = None
    plan: list[PlanStep] = Field(default_factory=list)
    plan_version: int = 0          # 每次重规划保留版本（不变量）
    status: TaskStatus = TaskStatus.CREATED
    created_at: datetime = Field(default_factory=utc_now)
    updated_at: datetime = Field(default_factory=utc_now)
    followup_question: Optional[str] = None
    blocked_reason: Optional[str] = None
    as_of: datetime = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# 证据层
# ---------------------------------------------------------------------------

class RawDocument(StrictModel):
    """原始证据：不可静默覆盖（store 以 doc_id+hash 去重追加）。"""

    doc_id: str
    source_id: str                 # 必须存在于 Rights Registry（硬门槛 §9.1）
    source_tier: SourceTier
    url: str
    title: str
    content: str
    published_at: datetime
    retrieved_at: datetime = Field(default_factory=utc_now)
    available_at: Optional[datetime] = None   # None → published_at
    content_hash: str = ""
    untrusted: bool = True         # 外部内容一律视为不可信（§14.1）

    @model_validator(mode="after")
    def _finalize(self) -> "RawDocument":
        if self.available_at is None:
            self.available_at = self.published_at
        if not self.content_hash:
            self.content_hash = sha256_of(self.content)[:16]
        return self


class EvidenceSpan(StrictModel):
    doc_id: str
    chunk_id: str
    quote: str                     # 原文片段，报告引用 claim_id 而非自由脚注
    char_start: int = 0
    char_end: int = 0


# ---------------------------------------------------------------------------
# ResearchClaim（§10.1 完整 Schema）
# ---------------------------------------------------------------------------

class ResearchClaim(StrictModel):
    claim_id: str
    instrument: str
    stance: Stance
    horizon: Horizon
    statement: str
    evidence_quote: str
    evidence: list[EvidenceSpan] = Field(default_factory=list)
    source_url: str
    source_id: str
    source_tier: SourceTier
    published_at: datetime
    available_at: datetime
    retrieved_at: datetime = Field(default_factory=utc_now)
    confidence: float = Field(0.5, ge=0.0, le=1.0)
    verification_status: VerificationStatus = VerificationStatus.UNVERIFIED
    valid_from: datetime = Field(default_factory=utc_now)
    expires_at: Optional[datetime] = None
    counter_claim_ids: list[str] = Field(default_factory=list)
    extractor_model: str = "deterministic-extractor-v1"   # demo 模式为确定性抽取
    prompt_version: str = "claim-extract-v2"
    content_hash: str = ""
    topic: str = ""                # fundamental / technical / event / flow / style
    metrics: dict[str, float] = Field(default_factory=dict)
    delay_lag_days: Optional[int] = None   # 13F 等滞后披露必须带延迟标签（§9.2）

    @model_validator(mode="after")
    def _invariants(self) -> "ResearchClaim":
        # 不变量：必须绑定证据与时间
        if not self.evidence_quote:
            raise ValueError("ResearchClaim 必须携带 evidence_quote")
        if self.evidence and self.statement and self.evidence_quote not in self.statement:
            # statement 可引用 evidence；quote 必须真实存在于证据文档（由 Verifier span 校验）
            pass
        if self.expires_at is not None and self.expires_at <= self.valid_from:
            raise ValueError("expires_at 必须晚于 valid_from")
        if not self.content_hash:
            self.content_hash = sha256_of([self.statement, self.evidence_quote])[:16]
        return self


class VerificationResult(StrictModel):
    claim_id: str
    status: VerificationStatus
    checks: dict[str, bool] = Field(default_factory=dict)   # freshness/span/number/negation/cross_source
    notes: list[str] = Field(default_factory=list)


class ClaimConflict(StrictModel):
    claim_a: str
    claim_b: str
    topic: str
    description: str
    resolution: Literal["human_judgment_required"] = "human_judgment_required"


class InjectionFinding(StrictModel):
    doc_id: str
    source_id: str
    pattern: str
    quote: str
    action: Literal["quarantined_as_data"] = "quarantined_as_data"


# ---------------------------------------------------------------------------
# Style Skill（§8）
# ---------------------------------------------------------------------------

class SkillStyleStats(StrictModel):
    sectors: dict[str, float] = Field(default_factory=dict)
    median_holding_days: float = 30.0
    momentum_bias: float = Field(0.0, ge=-1.0, le=1.0)
    valuation_bias: float = Field(0.0, ge=-1.0, le=1.0)


class Signal(StrictModel):
    """Skill 只能输出带 expiry 的 Signal，不可直接执行交易（§8.2）。"""

    source_id: str
    skill_version: str
    instrument: str
    direction: Literal["long", "flat", "short"] = "flat"
    strength: float = Field(0.0, ge=0.0, le=1.0)
    max_weight_pct: float = Field(2.0, ge=0, le=5, description="独立低权重上限")
    rationale: str
    evidence_claim_ids: list[str] = Field(default_factory=list)
    valid_from: datetime = Field(default_factory=utc_now)
    expires_at: Optional[datetime] = None
    drift_status: Literal["ok", "watch", "halted"] = "ok"


# ---------------------------------------------------------------------------
# DecisionPack（§16.1：关键结论 100% 可追溯）
# ---------------------------------------------------------------------------

class Scenario(StrictModel):
    kind: ScenarioKind
    label: str
    price_path: str
    probability_band: str
    key_drivers: list[str] = Field(default_factory=list)
    invalidation: str = ""         # 失效条件


class RiskItem(StrictModel):
    risk_id: str
    category: str                  # liquidity / event / data_gap / concentration / model
    description: str
    severity: Literal["low", "medium", "high"]
    mitigation: str = ""


class DecisionPack(StrictModel):
    task_id: str
    instrument: str
    as_of: datetime
    thesis: str
    thesis_claim_ids: list[str] = Field(default_factory=list)
    counter_thesis: str
    counter_claim_ids: list[str] = Field(default_factory=list)
    scenarios: list[Scenario] = Field(default_factory=list)
    risks: list[RiskItem] = Field(default_factory=list)
    suggested_position_pct: Optional[float] = None
    confidence: float = Field(0.0, ge=0.0, le=1.0)
    abstain: bool = False
    abstain_reason: Optional[str] = None
    no_action_conditions: list[str] = Field(default_factory=list)  # 什么情况下不应采取行动
    conflicts: list[ClaimConflict] = Field(default_factory=list)
    style_signals: list[Signal] = Field(default_factory=list, description="Style Skill 独立低权重信号（§11.1）")
    snapshot_hash: str = ""        # 数据/版本指纹：变化则旧 Approval 失效（§13.1）
    language_guard: bool = True    # 不使用保证性语言
    disclaimer: str = "仅供研究与模拟，不构成投资建议；最终判断由授权用户承担。"

    @field_validator("thesis_claim_ids", "counter_claim_ids")
    @classmethod
    def _claims_required_for_key_conclusions(cls, v: list[str]) -> list[str]:
        # 不变量：关键结论 100% 绑定 claim_id（由 Composer 保证非空；此处禁止空白 id）
        if any((not c or not c.strip()) for c in v):
            raise ValueError("关键结论必须绑定非空 claim_id")
        return v


# ---------------------------------------------------------------------------
# 审批与模拟交易（§13）
# ---------------------------------------------------------------------------

class SnapshotFingerprint(StrictModel):
    """批准快照：任何数据、模型、Skill 或策略版本变化都会使旧批准失效。"""

    pack_snapshot_hash: str
    claim_hashes: list[str]
    skill_versions: list[str]
    market_as_of: Optional[datetime] = None


class Approval(StrictModel):
    approval_id: str
    task_id: str
    reviewer_id: str
    decision: ApprovalDecision
    snapshot_hash: str
    approved_at: datetime = Field(default_factory=utc_now)
    note: str = ""
    invalidated: bool = False
    invalidated_reason: Optional[str] = None


class PaperOrderIntent(StrictModel):
    intent_id: str
    task_id: str
    approval_id: str
    idempotency_key: str           # 不变量：外部副作用必须幂等（§7.2）
    account: str = "TRACEALPHA-PAPER-001"
    ticker: str
    action: Literal["BUY", "SELL"] = "BUY"
    qty: float = Field(..., gt=0)
    limit_price: float = Field(..., gt=0)
    paper_only: Literal[True] = True
    created_at: datetime = Field(default_factory=utc_now)
    status: OrderStatus = OrderStatus.CREATED
    rejection_reasons: list[str] = Field(default_factory=list)


class PaperOrderResult(StrictModel):
    intent_id: str
    idempotency_key: str
    status: OrderStatus
    filled_qty: float = 0.0
    avg_fill_price: Optional[float] = None
    commission: float = 0.0
    message: str = ""
    reconciled: bool = False       # UNKNOWN → 对账后恢复
    submitted_at: Optional[datetime] = None
    updated_at: datetime = Field(default_factory=utc_now)


# ---------------------------------------------------------------------------
# Risk / Audit / Timeline
# ---------------------------------------------------------------------------

class RiskCheck(StrictModel):
    check_id: str
    rule: str                      # single_name_weight / industry_weight / ...
    limit_value: str
    observed_value: str
    passed: bool
    decision: RiskDecision = RiskDecision.PASS
    reason_code: Optional[str] = None


class AuditEvent(StrictModel):
    event_id: str
    task_id: Optional[str] = None
    actor: str                     # user:researcher / agent:planner / reviewer / system
    action: str
    object_ref: str
    version: str = "v1"
    payload: dict[str, Any] = Field(default_factory=dict)
    timestamp: datetime = Field(default_factory=utc_now)


class TimelineEvent(StrictModel):
    event_id: str
    task_id: str
    seq: int
    agent: AgentName
    kind: str                      # plan_start / tool_call / claim / verify / blocked ...
    title: str
    detail: str = ""
    status: Literal["ok", "warn", "blocked", "failed"] = "ok"
    duration_ms: int = 0
    created_at: datetime = Field(default_factory=utc_now)
