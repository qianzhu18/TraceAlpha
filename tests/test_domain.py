"""Unit：Schema 不变量、点时逻辑、风险规则、幂等 key（§18 Unit 层）。"""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from tracealpha_domain import (
    Approval,
    ApprovalDecision,
    DecisionPack,
    EvidenceSpan,
    PaperOrderIntent,
    RawDocument,
    ResearchClaim,
    Scenario,
    ScenarioKind,
    SourceTier,
    Stance,
    VerificationStatus,
    sha256_of,
)


def _doc(**kw):
    base = dict(
        doc_id="d1", source_id="sec-edgar", source_tier=SourceTier.REGULATORY,
        url="https://sec.gov/x", title="t", content="Revenue was $9,870 million.",
        published_at=datetime.now(timezone.utc),
    )
    base.update(kw)
    return RawDocument(**base)


class TestResearchClaimInvariants:
    def test_claim_requires_evidence_quote(self):
        with pytest.raises(ValidationError):
            ResearchClaim(
                claim_id="c1", instrument="CRM", stance=Stance.SUPPORT, horizon="weeks",
                statement="s", evidence_quote="", source_url="u", source_id="sec-edgar",
                source_tier=SourceTier.REGULATORY,
                published_at=datetime.now(timezone.utc),
                available_at=datetime.now(timezone.utc),
            )

    def test_claim_expires_after_valid_from(self):
        now = datetime.now(timezone.utc)
        with pytest.raises(ValidationError):
            ResearchClaim(
                claim_id="c1", instrument="CRM", stance=Stance.SUPPORT, horizon="weeks",
                statement="s", evidence_quote="q", source_url="u", source_id="sec-edgar",
                source_tier=SourceTier.REGULATORY,
                published_at=now, available_at=now,
                valid_from=now, expires_at=now - timedelta(days=1),
            )

    def test_extra_fields_forbidden(self):
        now = datetime.now(timezone.utc)
        with pytest.raises(ValidationError):
            ResearchClaim(
                claim_id="c1", instrument="CRM", stance=Stance.SUPPORT, horizon="weeks",
                statement="s", evidence_quote="q", source_url="u", source_id="sec-edgar",
                source_tier=SourceTier.REGULATORY, published_at=now, available_at=now,
                fabricated_field=1,
            )


class TestDecisionPackInvariants:
    def test_key_conclusions_must_bind_claim_ids(self):
        now = datetime.now(timezone.utc)
        with pytest.raises(ValidationError):
            DecisionPack(
                task_id="t", instrument="CRM", as_of=now,
                thesis="x", thesis_claim_ids=[""],   # 空 id 违反可追溯不变量
                counter_thesis="y", counter_claim_ids=["c2"],
                scenarios=[Scenario(kind=ScenarioKind.BASE, label="b", price_path="p",
                                    probability_band="band")],
            )


class TestPaperOrderIntent:
    def test_paper_only_is_hard_true(self):
        now = datetime.now(timezone.utc)
        intent = PaperOrderIntent(
            intent_id="i", task_id="t", approval_id="a", idempotency_key="k",
            qty=10, limit_price=100.0, ticker="CRM", created_at=now,
        )
        assert intent.paper_only is True

    def test_qty_must_be_positive(self):
        with pytest.raises(ValidationError):
            PaperOrderIntent(
                intent_id="i", task_id="t", approval_id="a", idempotency_key="k",
                qty=0, limit_price=100.0,
            )


class TestPitTimestamps:
    def test_raw_document_defaults_available_at(self):
        now = datetime.now(timezone.utc)
        d = _doc(published_at=now)
        assert d.available_at == now
        assert d.content_hash
        assert d.untrusted is True       # 外部内容一律不可信

    def test_sha256_deterministic(self):
        assert sha256_of({"a": 1, "b": 2}) == sha256_of({"b": 2, "a": 1})


class TestApprovalSnapshot:
    def test_approval_carries_snapshot_hash(self):
        now = datetime.now(timezone.utc)
        a = Approval(approval_id="x", task_id="t", reviewer_id="risk-lead",
                     decision=ApprovalDecision.APPROVED, snapshot_hash="abc", approved_at=now)
        assert a.snapshot_hash == "abc"
        assert a.invalidated is False
