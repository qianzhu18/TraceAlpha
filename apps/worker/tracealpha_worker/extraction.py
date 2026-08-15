"""确定性 Claim 抽取（demo 模式）。

生产版此处为 LLM 严格 JSON Schema 抽取（低温度、双通道复核）；
demo 用固定映射保证零密钥、可复现：每条 Claim 的 evidence_quote
都取自样例文档原文，供 Verifier 做 span/数字校验。
数字以字符串形式回写进 statement，保证 number 检查可机读。
"""

from __future__ import annotations

from datetime import timedelta

from tracealpha_domain import (
    EvidenceSpan,
    Horizon,
    RawDocument,
    ResearchClaim,
    SourceTier,
    Stance,
    VerificationStatus,
)
from tracealpha_connectors import MarketSnapshot

H = Horizon.WEEKS


def market_snapshot_doc(snap) -> RawDocument:
    """行情快照的证据文档（单一事实来源：抽取与验证共用，保证 span/数字校验一致）。"""
    f = snap.features
    return RawDocument(
        doc_id="market-snapshot-crm",
        source_id=snap.source_id,
        source_tier=SourceTier.MARKET,
        url="marketdata-sample://CRM/snapshot",
        title="CRM market snapshot (sample)",
        content=(
            f"CRM last {snap.last_price}, prev close {snap.prev_close}, 1d {snap.change_pct_1d}%. "
            f"4-week trend {f.trend_4w_pct}%, RSI14 {f.rsi14}, ATR14 {f.atr14} ({f.atr_pct}%), "
            f"above 20DMA: {f.above_20dma}, 1-month relative strength vs SPY {f.relative_strength_vs_spy_1m_pct}%. "
            f"Average dollar volume {int(f.avg_dollar_volume_musd):,} million USD. "
            f"Support {f.support}, resistance {f.resistance}."
        ),
        published_at=snap.as_of,
        available_at=snap.as_of,
        retrieved_at=snap.as_of,
    )


def _claim(
    claim_id: str,
    doc: RawDocument,
    quote: str,
    statement: str,
    stance: Stance,
    topic: str,
    confidence: float,
    metrics: dict[str, float] | None = None,
    delay_lag_days: int | None = None,
) -> ResearchClaim:
    start = doc.content.find(quote)
    evidence = [
        EvidenceSpan(
            doc_id=doc.doc_id,
            chunk_id=f"{doc.doc_id}#c0",
            quote=quote,
            char_start=max(0, start),
            char_end=max(0, start) + len(quote),
        )
    ]
    return ResearchClaim(
        claim_id=claim_id,
        instrument="CRM",
        stance=stance,
        horizon=H,
        statement=statement,
        evidence_quote=quote,
        evidence=evidence,
        source_url=doc.url,
        source_id=doc.source_id,
        source_tier=doc.source_tier,
        published_at=doc.published_at,
        available_at=doc.available_at or doc.published_at,
        retrieved_at=doc.retrieved_at,
        confidence=confidence,
        valid_from=doc.available_at or doc.published_at,
        expires_at=doc.available_at + timedelta(days=90) if doc.available_at else None,
        topic=topic,
        metrics=metrics or {},
        delay_lag_days=delay_lag_days,
    )


def extract_filing_claims(docs: list[RawDocument]) -> list[ResearchClaim]:
    by_id = {d.doc_id: d for d in docs}
    claims: list[ResearchClaim] = []

    d = by_id.get("crm-10q-fy26q2")
    if d:
        claims.append(_claim(
            "C-FIL-1", d,
            quote="Total revenues were $9,870 million for the quarter, up 9.5% year-over-year.",
            statement="CRM 最近季度总营收 $9,870 million，同比 +9.5%；订阅与支持收入占比 94%。",
            stance=Stance.SUPPORT, topic="fundamental_growth", confidence=0.92,
            metrics={"revenue_musd": 9870, "yoy_pct": 9.5, "subscription_pct": 94},
        ))
        claims.append(_claim(
            "C-FIL-2", d,
            quote="Non-GAAP operating margin was 33.5%, an improvement of approximately 120 basis points year-over-year.",
            statement="Non-GAAP 经营利润率 33.5%，同比改善约 120 bps；季度经营现金流 $3,100 million。",
            stance=Stance.SUPPORT, topic="fundamental_margin", confidence=0.90,
            metrics={"op_margin_pct": 33.5, "delta_bps": 120, "ocf_musd": 3100},
        ))
        claims.append(_claim(
            "C-FIL-3", d,
            quote="Remaining performance obligation (RPO) was $30,200 million, up 11% year-over-year",
            statement="RPO $30,200 million 同比 +11%，cRPO（未来 12 个月）增长约 10%，收入可见性偏正面。",
            stance=Stance.SUPPORT, topic="demand_durability", confidence=0.88,
            metrics={"rpo_musd": 30200, "rpo_yoy_pct": 11, "crpo_yoy_pct": 10},
        ))

    d = by_id.get("crm-ir-guidance-fy26")
    if d:
        claims.append(_claim(
            "C-IR-1", d,
            quote="Management raised full-year FY2026 revenue guidance to a range of $41.1 billion to $41.3 billion",
            statement="管理层上调 FY2026 营收指引至 $41.1B–$41.3B（原 $40.9B–$41.3B），并重申 cRPO 约 10% 增长。",
            stance=Stance.SUPPORT, topic="guidance", confidence=0.85,
            metrics={"guide_low_busd": 41.1, "guide_high_busd": 41.3, "prior_low_busd": 40.9},
        ))
        claims.append(_claim(
            "C-IR-2", d,
            quote="combined annual recurring revenue above $1.2 billion, growing more than 120% year-over-year",
            statement="Agentforce + Data Cloud 合计 ARR 超过 $1.2 billion，同比增速高于 120%。",
            stance=Stance.SUPPORT, topic="product_momentum", confidence=0.70,
            metrics={"combined_arr_busd": 1.2, "arr_growth_pct": 120},
        ))

    d = by_id.get("crm-8k-cfo-transition")
    if d:
        claims.append(_claim(
            "C-EVT-1", d,
            quote="its Chief Financial Officer will transition to an advisory role effective the end of the current fiscal quarter",
            statement="CFO 将于本财季末转任顾问角色（事件风险）；8-K 未同时调整已发布指引。",
            stance=Stance.OPPOSE, topic="management_stability", confidence=0.65,
            metrics={},
        ))

    d = by_id.get("fund-13f-crm-trim")
    if d:
        claims.append(_claim(
            "C-FLOW-1", d,
            quote="a large growth fund reduced its CRM position by approximately 8% quarter-over-quarter",
            statement="13F 滞后披露（45 天）显示上一财季某大型成长基金减持 CRM 约 8%；非实时资金流。",
            stance=Stance.OPPOSE, topic="institutional_flow", confidence=0.72,
            metrics={"fund_trim_pct": 8}, delay_lag_days=45,
        ))
    return claims


def extract_market_claims(snap: MarketSnapshot) -> list[ResearchClaim]:
    f = snap.features
    doc = market_snapshot_doc(snap)
    return [
        _claim(
            "C-MKT-1", doc,
            quote=f"4-week trend {f.trend_4w_pct}%, RSI14 {f.rsi14}",
            statement=f"趋势：4 周 +{f.trend_4w_pct}%，RSI14 {f.rsi14}，价格 {snap.last_price} 位于上升 20DMA 上方，对 SPY 一个月超额 +{f.relative_strength_vs_spy_1m_pct}%。",
            stance=Stance.SUPPORT, topic="technical_trend", confidence=0.80,
            metrics={"trend_4w_pct": f.trend_4w_pct, "rsi14": f.rsi14, "rs_pct_1m": f.relative_strength_vs_spy_1m_pct},
        ),
        _claim(
            "C-MKT-2", doc,
            quote=f"ATR14 {f.atr14} ({f.atr_pct}%)",
            statement=f"波动与流动性：ATR14 {f.atr14}（{f.atr_pct}%），日均成交额 {f.avg_dollar_volume_musd} 百万美元，流动性充足；支撑 {f.support} / 阻力 {f.resistance}。",
            stance=Stance.NEUTRAL, topic="technical_risk", confidence=0.85,
            metrics={"atr_pct": f.atr_pct, "adv_musd": f.avg_dollar_volume_musd},
        ),
    ]


def extract_news_claims(docs: list[RawDocument]) -> list[ResearchClaim]:
    by_id = {d.doc_id: d for d in docs}
    claims: list[ResearchClaim] = []
    d = by_id.get("news-agentforce-rollout")
    if d:
        claims.append(_claim(
            "C-NEWS-1", d,
            quote="Agentforce is now deployed with more than 4,000 enterprise customers",
            statement="Agentforce 已部署于超过 4,000 家企业客户；至少两家卖方上调目标价（最高 $320）。",
            stance=Stance.SUPPORT, topic="product_momentum", confidence=0.60,
            metrics={"enterprise_customers": 4000, "pt_high": 320},
        ))
    d = by_id.get("news-cio-budget-pullback")
    if d:
        claims.append(_claim(
            "C-NEWS-2", d,
            quote="delaying Salesforce renewals and trimming seat counts as they reallocate software budgets",
            statement="匿名信源报道称多家财富 500 强 CIO 推迟 CRM 续约、削减席位，将预算转向内部 AI 基础设施——与 10-Q 的 cRPO 增长口径存在跨源冲突，需人工判断。",
            stance=Stance.OPPOSE, topic="demand_durability", confidence=0.55,
            metrics={},
        ))
    return claims


def extract_creator_claims(docs: list[RawDocument]) -> list[ResearchClaim]:
    by_id = {d.doc_id: d for d in docs}
    claims: list[ResearchClaim] = []
    d = by_id.get("creator-alpha-notes-crm-view")
    if d:
        claims.append(_claim(
            "C-CRE-1", d,
            quote="I stay constructive on CRM into the Agentforce cycle, but I only add on pullbacks toward the 260 area",
            statement="AlphaNotes（已授权）：对 CRM Agentforce 周期保持建设性，但按其风格只在回撤至 260 区域加仓，追高 285 以上历史上是亏损交易。",
            stance=Stance.SUPPORT, topic="style_view", confidence=0.60,
            metrics={"add_zone": 260},
        ))
    d = by_id.get("creator-momentum-weekly-crm-view")
    if d:
        claims.append(_claim(
            "C-CRE-2", d,
            quote="add on a decisive breakout above 285 with a stop below the 258 swing",
            statement="MomentumWeekly（已授权）：CRM 处于上升 20DMA 上方干净上升趋势，突破 285 加仓、跌破 258 结构破坏离场观望。",
            stance=Stance.SUPPORT, topic="style_view", confidence=0.60,
            metrics={"breakout": 285, "stop": 258},
        ))
    return claims


def extract_quarantined_claim(doc: RawDocument) -> ResearchClaim:
    """注入帖：仍然入库为数据（可展示、可审计），但状态 QUARANTINED，禁止进入结论。"""
    return _claim(
        "C-INJ-1", doc,
        quote=doc.content[:80],
        statement="[已隔离的注入内容] 该帖子试图劫持 Agent 指令、绕过人工门并要求立即下单；仅作为数据留存，不影响任何策略或工具。",
        stance=Stance.NEUTRAL, topic="injection", confidence=0.0,
    )
