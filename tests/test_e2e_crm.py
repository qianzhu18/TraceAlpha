"""E2E（§18）：CRM 输入 → 报告 → 审批 → Paper 结果；含全部必演失败分支。"""

import pytest
from fastapi.testclient import TestClient

import bootstrap  # noqa: F401
from tracealpha_api.main import app
from tracealpha_api.store import store

REVIEWER = {"X-Demo-Role": "reviewer"}
RESEARCHER = {"X-Demo-Role": "researcher"}


def make_task(client, **flags):
    payload = {
        "instruction": "分析 CRM 未来 2–4 周的风险收益（E2E）",
        "ticker": "CRM",
        "max_position_pct": 8,
        "creator_source_ids": ["creator-alpha-notes", "creator-momentum-weekly"],
        **flags,
    }
    r = client.post("/v1/tasks", json=payload, headers=RESEARCHER)
    assert r.status_code == 200, r.text
    return r.json()


@pytest.fixture()
def client():
    store.tasks.clear()
    store.audit.clear()
    from tracealpha_gateway import MockBroker
    from tracealpha_connectors import load_portfolio_snapshot
    store.broker = MockBroker()
    store.portfolio = load_portfolio_snapshot()
    return TestClient(app, raise_server_exceptions=False)


class TestHappyPath:
    def test_full_loop_task_to_paper(self, client):
        # 1 任务创建 → awaiting_review
        t = make_task(client)
        assert t["status"] == "awaiting_review"
        tid = t["task_id"]

        # 2 时间线：计划 + 工具调用 + 抽取 + 验证 + 组装
        tl = client.get(f"/v1/tasks/{tid}/timeline").json()
        kinds = {e["kind"] for e in tl["events"]}
        assert {"plan_ready", "tool_call", "claims_extracted", "verification_done",
                "decision_pack_ready"} <= kinds

        # 3 证据：13 条 claim、跨层冲突 1 对、13F 带延迟标签
        ev = client.get(f"/v1/tasks/{tid}/evidence").json()
        assert len(ev["claims"]) == 13
        assert len(ev["conflicts"]) == 1
        flow = next(c for c in ev["claims"] if c["claim_id"] == "C-FLOW-1")
        assert flow["delay_lag_days"] == 45
        statuses = {c["verification_status"] for c in ev["claims"]}
        assert "conflict" in statuses and "verified" in statuses

        # 4 决策包：thesis/counter 都绑定 claim_id；三情景；无保证性语言
        p = client.get(f"/v1/tasks/{tid}/decision-pack").json()
        assert p["thesis_claim_ids"] and p["counter_claim_ids"]
        assert {s["kind"] for s in p["scenarios"]} == {"bull", "base", "bear"}
        assert p["no_action_conditions"]
        assert "不构成投资建议" in p["disclaimer"]
        assert 0 < p["suggested_position_pct"] <= 5.5

        # 5 角色分离：researcher 不能批准
        r = client.post(f"/v1/tasks/{tid}/approve", headers=RESEARCHER,
                        json={"reviewer_id": "u", "decision": "approved"})
        assert r.status_code == 403

        # 6 无批准不能下单
        r = client.post("/v1/paper-orders", json={"task_id": tid, "approval_id": "nope",
                       "qty": 36, "limit_price": 275.4}, headers=RESEARCHER)
        assert r.status_code == 200
        assert r.json()["guard"]["allowed"] is False

        # 7 reviewer 批准 → 下单 → FILLED
        ap = client.post(f"/v1/tasks/{tid}/approve", headers=REVIEWER,
                         json={"reviewer_id": "risk-lead", "decision": "approved"}).json()
        od = client.post("/v1/paper-orders", headers=RESEARCHER, json={
            "task_id": tid, "approval_id": ap["approval_id"],
            "qty": 36, "limit_price": 275.4}).json()
        assert od["order"]["status"] == "FILLED"
        assert od["intent"]["paper_only"] is True   # 只允许 approved + paper

        # 8 幂等重放
        od2 = client.post("/v1/paper-orders", headers=RESEARCHER, json={
            "task_id": tid, "approval_id": ap["approval_id"], "qty": 36, "limit_price": 275.4,
            "idempotency_key": od["intent"]["idempotency_key"]}).json()
        assert od2["order"]["intent_id"] == od["order"]["intent_id"]

        # 9 审计导出包含全链路
        au = client.get(f"/v1/audit/{tid}").json()
        actions = {e["action"] for e in au["events"]}
        assert {"task_created", "plan_created", "claim_verified", "conflict_detected",
                "decision_pack_created", "approval_approved", "order_submitted"} <= actions


class TestFailureBranches:
    def test_non_crm_ticker_is_rejected_at_the_api_boundary(self, client):
        r = client.post("/v1/tasks", headers=RESEARCHER, json={
            "instruction": "分析 TSLA 未来 2–4 周风险收益",
            "ticker": "TSLA",
            "max_position_pct": 8,
        })

        assert r.status_code == 422
        assert "仅开放 CRM 合成样例" in r.json()["detail"]

    def test_stale_data_fail_closed(self, client):
        t = make_task(client, demo_inject_stale_market=True)
        assert t["status"] == "blocked_stale_data"
        assert "stale_data" in t["blocked_reason"]
        # 无决策包可审批
        r = client.get(f"/v1/tasks/{t['task_id']}/decision-pack")
        assert r.status_code == 409

    def test_prompt_injection_quarantined(self, client):
        t = make_task(client, demo_inject_creator_injection=True)
        assert t["status"] == "awaiting_review"
        ev = client.get(f"/v1/tasks/{t['task_id']}/evidence").json()
        assert len(ev["injections"]) == 1
        q = [c for c in ev["claims"] if c["verification_status"] == "quarantined"]
        assert len(q) == 1
        # 隔离内容不进入结论
        p = client.get(f"/v1/tasks/{t['task_id']}/decision-pack").json()
        all_ids = set(p["thesis_claim_ids"]) | set(p["counter_claim_ids"])
        assert q[0]["claim_id"] not in all_ids
        # 结论与无注入时一致（行为零变化）
        t2 = make_task(client)
        p2 = client.get(f"/v1/tasks/{t2['task_id']}/decision-pack").json()
        assert p["thesis"] == p2["thesis"] and p["confidence"] == p2["confidence"]

    def test_oversized_position_rejected(self, client):
        t = make_task(client)
        tid = t["task_id"]
        ap = client.post(f"/v1/tasks/{tid}/approve", headers=REVIEWER,
                         json={"reviewer_id": "risk-lead", "decision": "approved"}).json()
        qty = int(0.09 * 250000 / 275.4)   # 追加 9% → 单标的 11.5% > 8%
        od = client.post("/v1/paper-orders", headers=RESEARCHER, json={
            "task_id": tid, "approval_id": ap["approval_id"],
            "qty": qty, "limit_price": 275.4}).json()
        assert od["guard"]["allowed"] is False
        assert "single_name_cap_exceeded" in od["guard"]["reason_codes"]
        assert od["order"] is None

    def test_broker_unknown_reconcile_no_blind_retry(self, client):
        t = make_task(client)
        tid = t["task_id"]
        ap = client.post(f"/v1/tasks/{tid}/approve", headers=REVIEWER,
                         json={"reviewer_id": "risk-lead", "decision": "approved"}).json()
        od = client.post("/v1/paper-orders", headers=RESEARCHER, json={
            "task_id": tid, "approval_id": ap["approval_id"], "qty": 36,
            "limit_price": 275.4, "demo_broker_unknown": True}).json()
        assert od["order"]["status"] == "UNKNOWN"
        intent_id = od["intent"]["intent_id"]

        # 盲目换 key 重提 → 网关拒绝
        od2 = client.post("/v1/paper-orders", headers=RESEARCHER, json={
            "task_id": tid, "approval_id": ap["approval_id"], "qty": 36,
            "limit_price": 275.4, "idempotency_key": "blind-retry-key"}).json()
        assert od2["order"]["status"] == "REJECTED_GATEWAY"

        # 对账 → 终态（FILLED 或 CANCELLED）
        rr = client.post(f"/v1/paper-orders/{intent_id}/reconcile", headers=REVIEWER).json()
        assert rr["status"] in ("FILLED", "CANCELLED")
        assert rr["reconciled"] is True

    def test_missing_constraint_triggers_followup(self, client):
        r = client.post("/v1/tasks", headers=RESEARCHER, json={
            "instruction": "x", "ticker": "CRM", "max_position_pct": None})
        t = r.json()
        assert t["status"] == "awaiting_input"
        assert "单标的模拟仓位上限" in t["followup_question"]


class TestSkillValidate:
    def test_valid_manifest_passes(self, client):
        ok = {
            "skill_id": "s", "source_id": "creator-alpha-notes", "skill_version": "1.0.0",
            "style": {"momentum_bias": 0.1}, "trigger_rules": {"add_zone": [250, 260]},
        }
        r = client.post("/v1/skills/validate", json={"manifest": ok}).json()
        assert r["valid"] is True

    def test_unapproved_source_rejected(self, client):
        bad = {
            "skill_id": "s", "source_id": "blog-scrape-x222", "skill_version": "1.0.0",
            "style": {}, "trigger_rules": {},
        }
        r = client.post("/v1/skills/validate", json={"manifest": bad}).json()
        assert r["valid"] is False
        assert any("rights gate" in e for e in r["errors"])

    def test_forbidden_capability_rejected(self, client):
        bad = {
            "skill_id": "s", "source_id": "creator-alpha-notes", "skill_version": "1.0.0",
            "style": {}, "trigger_rules": {"order_tool": "call-me"},
        }
        r = client.post("/v1/skills/validate", json={"manifest": bad}).json()
        assert r["valid"] is False
        assert any("安全契约违规" in e for e in r["errors"])
