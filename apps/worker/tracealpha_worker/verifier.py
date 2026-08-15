"""Verifier（方案 §6 / §3.1 第4步）。

检查：发布时间与点时一致性、证据片段存在性、数字一致性、
否定语义、跨源冲突、数据新鲜度、提示注入隔离结果。
"""

from __future__ import annotations

from datetime import timedelta

from tracealpha_domain import (
    ClaimConflict,
    ResearchClaim,
    SourceTier,
    Stance,
    VerificationResult,
    VerificationStatus,
)

# 各层最大可接受数据年龄（相对任务 as_of）
TIER_MAX_AGE_DAYS = {
    SourceTier.REGULATORY: 120,
    SourceTier.COMPANY: 90,
    SourceTier.MARKET: 1,      # 行情快照必须 ~当日
    SourceTier.NEWS: 7,
    SourceTier.CREATOR: 30,
}
CONFLICT_CONFIDENCE_PENALTY = 0.15


def _numbers_in(value: float) -> str:
    """metrics 数值 -> 原文中应出现的字符串形式（demo 样例口径一致）。"""
    if float(value).is_integer() and abs(value) >= 1000:
        return f"{int(value):,}"
    if float(value).is_integer():
        return str(int(value))
    return str(value)


def check_claim(claim: ResearchClaim, docs_by_id: dict, as_of) -> VerificationResult:
    checks: dict[str, bool] = {}
    notes: list[str] = []

    # 1) 点时一致性：available_at <= as_of（不允许"未来数据"）
    checks["pit_available"] = claim.available_at <= as_of
    if not checks["pit_available"]:
        notes.append("available_at 晚于任务 as_of：使用了未来才可获得的数据")

    # 2) 证据片段存在（span match）
    doc = docs_by_id.get(claim.evidence[0].doc_id if claim.evidence else "")
    checks["evidence_span"] = bool(doc) and claim.evidence_quote in doc.content
    if not checks["evidence_span"]:
        notes.append("evidence_quote 未在原文中找到（span mismatch）")

    # 3) 数字一致性：metrics 数值必须出现在原文
    if claim.metrics and doc:
        missing = [k for k, v in claim.metrics.items() if _numbers_in(v) not in doc.content]
        checks["number_match"] = not missing
        if missing:
            notes.append(f"数字未在原文对齐: {missing}")
    else:
        checks["number_match"] = True

    # 4) 否定语义（demo 规则）：OPPOSE 断言不得把正面原文说成反面
    if claim.stance == Stance.OPPOSE:
        opposed_markers = ("trim", "reduced", "delay", "pullback", "transition", "risk", "冲突", "减持", "推迟")
        checks["negation_sanity"] = any(m in claim.evidence_quote.lower() or m in claim.statement for m in opposed_markers)
        if not checks["negation_sanity"]:
            notes.append("OPPOSE 断言缺少原文负面/限制性语义支撑")
    else:
        checks["negation_sanity"] = True

    # 5) 新鲜度（分层阈值）
    max_age = TIER_MAX_AGE_DAYS.get(claim.source_tier, 30)
    age_days = (as_of - claim.published_at).days
    checks["freshness"] = age_days <= max_age
    if not checks["freshness"]:
        notes.append(f"{claim.source_tier.value} 层数据年龄 {age_days}d 超过阈值 {max_age}d")

    # 6) 滞后披露标签（13F 等）
    if claim.topic == "institutional_flow":
        checks["lag_labelled"] = claim.delay_lag_days is not None
        if not checks["lag_labelled"]:
            notes.append("滞后披露未携带 delay_lag_days 标签")
    else:
        checks["lag_labelled"] = True

    if claim.verification_status == VerificationStatus.QUARANTINED:
        notes.append("内容含提示注入，已隔离为数据；不参与结论")
        return VerificationResult(claim_id=claim.claim_id, status=VerificationStatus.QUARANTINED, checks=checks, notes=notes)

    hard_fail = not (checks["pit_available"] and checks["evidence_span"] and checks["number_match"] and checks["negation_sanity"])
    if hard_fail:
        return VerificationResult(claim_id=claim.claim_id, status=VerificationStatus.INSUFFICIENT, checks=checks, notes=notes)
    if not checks["freshness"]:
        return VerificationResult(claim_id=claim.claim_id, status=VerificationStatus.STALE, checks=checks, notes=notes)
    return VerificationResult(claim_id=claim.claim_id, status=VerificationStatus.VERIFIED, checks=checks, notes=notes)


def detect_conflicts(claims: list[ResearchClaim]) -> list[ClaimConflict]:
    """跨源冲突：同 instrument + 同 topic、stance 相反、来源层不同。

    规则（§3.2）：并列展示，不由模型擅自消解；降低置信度并请求人工判断。
    """
    conflicts: list[ClaimConflict] = []
    seen: set[tuple[str, str]] = set()
    for a in claims:
        for b in claims:
            if a.claim_id >= b.claim_id:
                continue
            if a.instrument != b.instrument or a.topic != b.topic:
                continue
            if a.stance == b.stance or a.stance == Stance.NEUTRAL or b.stance == Stance.NEUTRAL:
                continue
            if a.source_tier == b.source_tier:
                continue
            if a.verification_status == VerificationStatus.QUARANTINED or b.verification_status == VerificationStatus.QUARANTINED:
                continue
            key = tuple(sorted((a.claim_id, b.claim_id)))
            if key in seen:
                continue
            seen.add(key)
            conflicts.append(
                ClaimConflict(
                    claim_a=a.claim_id,
                    claim_b=b.claim_id,
                    topic=a.topic,
                    description=(
                        f"权威层（{a.source_tier.value}）与解释层（{b.source_tier.value}）在 "
                        f"『{a.topic}』上观点相反：{a.claim_id} vs {b.claim_id}。"
                        "系统并列展示双方证据，降低置信度，交由人工判断，不由模型消解。"
                    ),
                )
            )
    return conflicts


def apply_conflict_effects(claims: list[ResearchClaim], conflicts: list[ClaimConflict]) -> list[str]:
    """冲突双方：状态 CONFLICT + 互链 counter_claim_ids + 置信度惩罚。"""
    by_id = {c.claim_id: c for c in claims}
    affected: list[str] = []
    for cf in conflicts:
        for cid in (cf.claim_a, cf.claim_b):
            claim = by_id.get(cid)
            if claim is None:
                continue
            claim.verification_status = VerificationStatus.CONFLICT
            claim.confidence = round(max(0.05, claim.confidence - CONFLICT_CONFIDENCE_PENALTY), 2)
            other = cf.claim_b if cid == cf.claim_a else cf.claim_a
            if other not in claim.counter_claim_ids:
                claim.counter_claim_ids.append(other)
            if cid not in affected:
                affected.append(cid)
    return affected
