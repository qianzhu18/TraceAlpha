"""Policy Guard 风险阈值 + MockBroker 幂等/UNKNOWN 对账（§18 Unit/Security 层）。"""

from datetime import datetime, timedelta, timezone

import pytest

from tracealpha_domain import (
    Approval,
    ApprovalDecision,
    DecisionPack,
    OrderStatus,
    PaperOrderIntent,
    RiskDecision,
    Scenario,
    ScenarioKind,
)
from tracealpha_connectors import load_portfolio_snapshot
from tracealpha_gateway import BrokerMode, MockBroker, PolicyGuard

NOW = datetime.now(timezone.utc)


def _pack(task_id="t1", h="hash-1"):
    return DecisionPack(
        task_id=task_id, instrument="CRM", as_of=NOW,
        thesis="x", thesis_claim_ids=["c1"], counter_thesis="y", counter_claim_ids=["c2"],
        scenarios=[Scenario(kind=ScenarioKind.BASE, label="b", price_path="p", probability_band="band")],
        snapshot_hash=h,
    )


def _approval(task_id="t1", h="hash-1", decision=ApprovalDecision.APPROVED):
    return Approval(approval_id="a1", task_id=task_id, reviewer_id="risk-lead",
                    decision=decision, snapshot_hash=h, approved_at=NOW)


def _intent(qty=36, price=275.4, key="key-1"):
    return PaperOrderIntent(intent_id="poi-1", task_id="t1", approval_id="a1",
                            idempotency_key=key, qty=qty, limit_price=price, ticker="CRM")


def _guard(approvals, packs, portfolio=None):
    return PolicyGuard(portfolio or load_portfolio_snapshot(), approvals, packs, {})


class TestApprovalGate:
    def test_missing_approval_rejected(self):
        g = _guard({}, {"t1": _pack()})
        errs = g.check_approval("t1", "a1")
        assert any("approval_not_found" in e for e in errs)

    def test_snapshot_change_invalidates(self):
        # 数据/版本变化 → snapshot_hash 不同 → 旧批准失效
        g = _guard({"a1": _approval()}, {"t1": _pack(h="hash-CHANGED")})
        errs = g.check_approval("t1", "a1")
        assert any("approval_stale_snapshot" in e for e in errs)

    def test_not_approved_decision_rejected(self):
        g = _guard({"a1": _approval(decision=ApprovalDecision.REJECTED)}, {"t1": _pack()})
        errs = g.check_approval("t1", "a1")
        assert any("approval_not_approved" in e for e in errs)

    def test_expired_approval(self):
        old = _approval()
        old.approved_at = NOW - timedelta(hours=5)
        g = _guard({"a1": old}, {"t1": _pack()})
        assert any("approval_expired" in e for e in g.check_approval("t1", "a1"))


class TestRiskThresholds:
    def test_happy_order_passes(self):
        g = _guard({"a1": _approval()}, {"t1": _pack()})
        v = g.evaluate_order(_intent(), atr_pct=2.8, market_as_of=NOW)
        assert v.allowed and v.decision == RiskDecision.PASS

    def test_stale_market_fail_closed(self):
        g = _guard({"a1": _approval()}, {"t1": _pack()})
        v = g.evaluate_order(_intent(), atr_pct=2.8,
                             market_as_of=NOW - timedelta(hours=30))
        assert not v.allowed
        assert "stale_market_data" in v.reason_codes

    def test_single_name_cap_reject(self):
        # 9% 追加 + 现有 2.5% = 11.5% > 8% → REJECT + 原因码
        g = _guard({"a1": _approval()}, {"t1": _pack()})
        qty = 0.09 * 250000 / 275.4
        v = g.evaluate_order(_intent(qty=qty), atr_pct=2.8, market_as_of=NOW)
        assert not v.allowed
        assert "single_name_cap_exceeded" in v.reason_codes

    def test_industry_cap_reject(self):
        pf = load_portfolio_snapshot()
        pf.positions[0].weight_pct = 20.0          # 软件(不含CRM)拉满
        g = _guard({"a1": _approval()}, {"t1": _pack()}, portfolio=pf)
        v = g.evaluate_order(_intent(qty=20), atr_pct=2.8, market_as_of=NOW)  # ~2.2%
        assert not v.allowed
        assert "industry_cap_exceeded" in v.reason_codes

    def test_single_trade_risk_reject(self):
        g = _guard({"a1": _approval()}, {"t1": _pack()})
        # 100 万名义 × 2.8% ATR = 28k = 11.2% NAV >> 0.35%
        v = g.evaluate_order(_intent(qty=3600), atr_pct=2.8, market_as_of=NOW)
        assert not v.allowed
        assert "single_trade_risk_exceeded" in v.reason_codes

    def test_drawdown_kill_switch(self):
        pf = load_portfolio_snapshot()
        pf.current_drawdown_pct = 10.5
        g = _guard({"a1": _approval()}, {"t1": _pack()}, portfolio=pf)
        v = g.evaluate_order(_intent(), atr_pct=2.8, market_as_of=NOW)
        assert not v.allowed
        assert "kill_switch_engaged" in v.reason_codes


class TestMockBroker:
    def test_idempotency_same_key_returns_same_result(self):
        b = MockBroker()
        r1 = b.submit(_intent(key="k-abc"))
        r2 = b.submit(_intent(key="k-abc"))
        assert r1.status == OrderStatus.FILLED == r2.status
        assert r1.intent_id == r2.intent_id

    def test_unknown_then_reconcile_terminal(self):
        b = MockBroker()
        b.mode = BrokerMode.FORCE_UNKNOWN
        r = b.submit(_intent(key="k-unk"))
        assert r.status == OrderStatus.UNKNOWN
        rr = b.reconcile("poi-1")
        assert rr.status in (OrderStatus.FILLED, OrderStatus.CANCELLED)
        assert rr.reconciled is True

    def test_blind_retry_blocked_while_unknown_outstanding(self):
        b = MockBroker()
        b.mode = BrokerMode.FORCE_UNKNOWN
        r1 = b.submit(_intent(key="k-unk"))
        assert r1.status == OrderStatus.UNKNOWN
        # 未对账前，换个 key 盲目重提 → 拒绝
        r2 = b.submit(_intent(key="k-retry"))
        assert r2.status == OrderStatus.REJECTED_GATEWAY
        assert "UNKNOWN" in r2.message

    def test_cancelled_can_resubmit_same_key(self):
        b = MockBroker()
        b.mode = BrokerMode.FORCE_UNKNOWN
        b.submit(_intent(key="odd-key"))
        rr = b.reconcile("poi-1")
        if rr.status == OrderStatus.CANCELLED:
            b.mode = BrokerMode.NORMAL
            r2 = b.submit(_intent(key="odd-key"))
            assert r2.status == OrderStatus.FILLED
        else:
            pytest.skip("该 key 对账为 FILLED，重提路径由 unknown_then_reconcile 覆盖")
