"""Decision Composer（方案 §6）：只消费已验证对象，输出可追溯 DecisionPack。

- 不生成保证性结论（language guard）；
- 证据不足允许 abstain；
- 情景用风险语言 + 失效条件，不承诺收益；
- snapshot_hash 绑定数据与版本，任何变化使旧批准失效（§13.1）。
"""

from __future__ import annotations

from tracealpha_domain import (
    DecisionPack,
    ResearchClaim,
    RiskItem,
    Scenario,
    ScenarioKind,
    Signal,
    Stance,
    VerificationStatus,
    ClaimConflict,
    sha256_of,
)

FORBIDDEN_LANGUAGE = ("保证", "稳赚", "一定上涨", "guarantee", "risk-free", "无风险")


def language_guard_ok(text: str) -> bool:
    low = text.lower()
    return not any(w.lower() in low for w in FORBIDDEN_LANGUAGE)


def _conviction(claims: list[ResearchClaim], signals: list[Signal]) -> float:
    support = [c.confidence for c in claims
               if c.stance == Stance.SUPPORT and c.verification_status == VerificationStatus.VERIFIED]
    oppose = [c.confidence for c in claims if c.stance == Stance.OPPOSE]
    if not support:
        return 0.0
    top = sorted(support, reverse=True)[:3]
    score = 0.6 * (sum(top) / len(top))
    if oppose:
        score -= 0.25 * (sum(oppose) / len(oppose))
    if any(s.direction == "long" for s in signals):
        score += 0.10
    return round(max(0.0, min(1.0, score)), 2)


def build_decision_pack(
    task_id: str,
    as_of,
    claims: list[ResearchClaim],
    conflicts: list[ClaimConflict],
    signals: list[Signal],
    market_last_price: float,
    support_level: float,
    resistance_level: float,
    headroom_pct: float,
) -> DecisionPack:
    verified = [c for c in claims if c.verification_status == VerificationStatus.VERIFIED]
    conflict_ids = {c.claim_id for c in claims if c.verification_status == VerificationStatus.CONFLICT}
    support_claims = [c for c in verified if c.stance == Stance.SUPPORT]
    oppose_claims = [c for c in claims if c.stance == Stance.OPPOSE and c.claim_id not in
                     {q.claim_id for q in claims if q.verification_status == VerificationStatus.QUARANTINED}]
    thesis_ids = [c.claim_id for c in support_claims][:5]
    counter_ids = [c.claim_id for c in oppose_claims][:5]

    conviction = _conviction(claims, signals)
    suggested = None
    abstain = False
    abstain_reason = None
    if len(support_claims) < 2:
        abstain = True
        abstain_reason = "已验证支持性证据不足 2 条（数据缺失/过期/冲突占优），系统选择 abstain 并说明下一步所需证据。"
    else:
        suggested = float(min(headroom_pct, max(0.5, float(int(conviction * 10)))))  # conviction 0.52 -> 5.0

    thesis = (
        f"基本面上，最近一季 10-Q 口径营收与利润率同步改善、RPO 增长稳健，管理层上调全年指引；"
        f"技术面上价格 {market_last_price} 处于上升趋势且相对大盘占优。"
        f"综合信念分 {conviction}，建议模拟关注仓位 {suggested if suggested is not None else '—'}%"
        f"（受单标的/行业/总仓位上限约束）。"
    ) if not abstain else (
        "证据不足以形成可行动结论；请补充权威层数据或解决冲突后再生成建议。"
    )
    counter = (
        f"反方：匿名 CIO 续约推迟报道与 10-Q 的 cRPO 口径存在跨源冲突；13F（滞后 45 天）显示大型基金减持约 8%；"
        f"CFO 过渡带来执行风险；价格跌破 {support_level} 则趋势结构破坏。"
    )

    scenarios = [
        Scenario(
            kind=ScenarioKind.BULL,
            label="情景 BULL：突破延续",
            price_path=f"放量突破 {resistance_level} 后向 300–310 区间演绎",
            probability_band="概率带：约 25–35%（主观校准，非承诺）",
            key_drivers=["cRPO 口径维持约 10% 增长", "Agentforce ARR 兑现", "大盘风险偏好稳定"],
            invalidation=f"突破失败、收盘跌回 {resistance_level} 下方",
        ),
        Scenario(
            kind=ScenarioKind.BASE,
            label="情景 BASE：区间消化",
            price_path=f"在 {support_level}–{resistance_level} 区间震荡，重心缓慢上移",
            probability_band="概率带：约 45–55%（主观校准，非承诺）",
            key_drivers=["指引不变", "续约推迟报道未被权威数据证实", "成交额维持流动性充足"],
            invalidation=f"收盘跌破 {support_level} 或出现新的负面权威披露",
        ),
        Scenario(
            kind=ScenarioKind.BEAR,
            label="情景 BEAR：需求恶化",
            price_path=f"跌破 {support_level} 后下探 240–250，波动放大（ATR 约 2.8%）",
            probability_band="概率带：约 15–25%（主观校准，非承诺）",
            key_drivers=["CIO 缩减席位被 10-K/下季 10-Q 证实", "宏观软件预算收缩", "CFO 过渡执行不顺"],
            invalidation="权威层披露重新确认需求韧性",
        ),
    ]

    risks = [
        RiskItem(risk_id="R-1", category="event", severity="medium",
                 description="约 5 周后下一次财报 + CFO 过渡期，事件窗口波动放大",
                 mitigation="事件前控制加仓节奏；人工确认门复核"),
        RiskItem(risk_id="R-2", category="data_gap", severity="high",
                 description="『CIO 续约推迟』为匿名信源报道，与监管层 cRPO 口径冲突且暂无权威反驳",
                 mitigation="并列展示双方证据；等待权威披露或人工判断后再行动"),
        RiskItem(risk_id="R-3", category="concentration", severity="medium",
                 description="软件行业现有权重接近行业上限，新增仓位空间受限",
                 mitigation="Policy Guard 在行业 25% 上限处硬拦截"),
        RiskItem(risk_id="R-4", category="model", severity="low",
                 description="MomentumWeekly Skill 处于漂移 watch 状态，信号权重保持低位",
                 mitigation="漂移升级即自动降权/停用（§8.1）"),
    ]

    no_action_conditions = [
        f"收盘跌破 {support_level}（趋势结构破坏）时不应加仓",
        "软件行业权重将达到 25% 上限时不加仓",
        "CIO 缩减席位的证据被权威层证实且无反驳时不加仓",
        "行情快照或账户数据过期（fail closed）时不生成可批准订单",
        "两个 Creator Skill 同步转为看空或停用时不加仓",
    ]

    claim_hashes = sorted(c.content_hash for c in claims)
    skill_versions = sorted({s.skill_version for s in signals}) or ["no-skill"]
    snapshot_hash = sha256_of({
        "claims": claim_hashes,
        "skills": skill_versions,
        "market": market_last_price,
        "as_of": as_of.isoformat(),
        "composer": "decision-composer-v1",
    })

    pack = DecisionPack(
        task_id=task_id,
        instrument="CRM",
        as_of=as_of,
        thesis=thesis,
        thesis_claim_ids=thesis_ids,
        counter_thesis=counter,
        counter_claim_ids=counter_ids,
        scenarios=scenarios,
        risks=risks,
        suggested_position_pct=suggested,
        confidence=conviction,
        abstain=abstain,
        abstain_reason=abstain_reason,
        no_action_conditions=no_action_conditions,
        conflicts=conflicts,
        style_signals=signals,
        snapshot_hash=snapshot_hash,
    )
    # 不变量自检：关键结论 100% 绑定 claim_id + 无保证性语言
    if not abstain and (not pack.thesis_claim_ids):
        raise ValueError("DecisionPack 关键结论必须绑定 claim_id")
    combined = pack.thesis + pack.counter_thesis
    if not language_guard_ok(combined):
        raise ValueError("DecisionPack 使用了禁止的保证性语言")
    return pack
