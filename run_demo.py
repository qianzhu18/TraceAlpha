#!/usr/bin/env python3
"""make demo：无头端到端演示（不需要任何 API 密钥）。

按附录 B《Demo 验收脚本》走完 7 步主链路 + §3.2 四条必演失败分支，
产物写入 demo_output/（task JSON、审计导出、控制台轨迹），
可直接作为复赛「运行证据」附件。
"""

from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import bootstrap  # noqa: F401

from fastapi.testclient import TestClient
from tracealpha_api.main import app
from tracealpha_api.store import store
from tracealpha_gateway import MockBroker
from tracealpha_connectors import load_portfolio_snapshot

OUT = ROOT / "demo_output"
OUT.mkdir(exist_ok=True)
STAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
REVIEWER = {"X-Demo-Role": "reviewer"}
RESEARCHER = {"X-Demo-Role": "researcher"}

LINE = "─" * 74


def section(title: str) -> None:
    print(f"\n{LINE}\n▶ {title}\n{LINE}")


def new_client() -> TestClient:
    store.tasks.clear()
    store.audit.clear()
    store.broker = MockBroker()
    store.portfolio = load_portfolio_snapshot()
    return TestClient(app, raise_server_exceptions=False)


def create(c: TestClient, **flags) -> dict:
    r = c.post("/v1/tasks", headers=RESEARCHER, json={
        "instruction": "分析 CRM 未来 2–4 周的风险收益：结合最新 10-Q、管理层指引、价格形态、"
                       "近 7 日新闻和两个已授权 Creator Skill；单标的模拟仓位上限 8%。",
        "ticker": "CRM", "max_position_pct": 8,
        "creator_source_ids": ["creator-alpha-notes", "creator-momentum-weekly"],
        **flags,
    })
    return r.json()


def main() -> int:
    print("╔" + "═" * 72)
    print("║  TraceAlpha Demo —— 可追溯股票投研与决策支持（Paper-only / 合成样例）")
    print("╚" + "═" * 72)
    artifacts: dict = {"generated_at": datetime.now(timezone.utc).isoformat(), "runs": []}

    # ================= 1. 主链路（附录 B 步骤 1–3, 5）=========================
    section("1/6 主链路：任务 → 计划 → 证据 → 验证 → Decision Pack")
    c = new_client()
    t = create(c)
    tid = t["task_id"]
    print(f"  task_id={tid}  status={t['status']}")

    tl = c.get(f"/v1/tasks/{tid}/timeline").json()
    for e in tl["events"]:
        icon = {"ok": "·", "warn": "⚠", "blocked": "⛔", "failed": "✗"}[e["status"]]
        print(f"  {icon} [{e['agent']:16s}] {e['title']}")
    ev = c.get(f"/v1/tasks/{tid}/evidence").json()
    print(f"  证据：{len(ev['docs'])} 份文档 / {len(ev['claims'])} 条 Claim / "
          f"{len(ev['conflicts'])} 对跨源冲突")
    p = c.get(f"/v1/tasks/{tid}/decision-pack").json()
    print(f"  Pack：conviction={p['confidence']} 建议模拟仓位={p['suggested_position_pct']}% "
          f"snapshot={p['snapshot_hash'][:12]}…")
    print(f"  Thesis 绑定: {', '.join(p['thesis_claim_ids'])}")
    print(f"  Counter 绑定: {', '.join(p['counter_claim_ids'])}")
    print(f"  反方论据: {p['counter_thesis'][:64]}…")
    artifacts["runs"].append({"run": "happy", "task_id": tid, "status": t["status"],
                              "pack": p, "evidence_summary": {
                                  "docs": len(ev["docs"]), "claims": len(ev["claims"]),
                                  "conflicts": len(ev["conflicts"])}})

    # ================= 2. 人工门 + 模拟订单（附录 B 步骤 6–7）==================
    section("2/6 人工确认门 + Policy Guard + MockBroker 成交")
    r = c.post(f"/v1/tasks/{tid}/approve", headers=RESEARCHER,
               json={"reviewer_id": "u1", "decision": "approved"})
    print(f"  Researcher 尝试批准 → HTTP {r.status_code}（角色分离：只有 Reviewer/Risk 可批准）")
    ap = c.post(f"/v1/tasks/{tid}/approve", headers=REVIEWER,
                json={"reviewer_id": "risk-lead", "decision": "approved"}).json()
    print(f"  Reviewer 批准 → approval_id={ap['approval_id']} snapshot={ap['snapshot_hash'][:12]}…")
    qty = int(p["suggested_position_pct"] / 100 * 250000 / 275.4)
    od = c.post("/v1/paper-orders", headers=RESEARCHER, json={
        "task_id": tid, "approval_id": ap["approval_id"],
        "qty": qty, "limit_price": 275.4}).json()
    for chk in od["guard"]["checks"]:
        print(f"  {'✅' if chk['passed'] else '❌'} {chk['rule']}: "
              f"{chk['observed_value']} (限 {chk['limit_value']})")
    print(f"  订单结果: {od['order']['status']} {od['order']['filled_qty']}股 "
          f"@ ${od['order']['avg_fill_price']}（佣金 ${od['order']['commission']}）")
    au = c.get(f"/v1/audit/{tid}").json()
    print(f"  审计事件 {au['count']} 条（append-only）")
    artifacts["runs"].append({"run": "paper", "task_id": tid, "order": od["order"],
                              "audit_count": au["count"]})

    # ================= 3. 失败分支 A：数据过期 fail closed ====================
    section("3/6 失败分支A：行情数据过期 → stale_data 拦截（fail closed）")
    c = new_client()
    t = create(c, demo_inject_stale_market=True)
    print(f"  task={t['task_id']} status={t['status']}")
    print(f"  blocked_reason: {t['blocked_reason'][:96]}…")
    r = c.get(f"/v1/tasks/{t['task_id']}/decision-pack")
    print(f"  Decision Pack 接口 → HTTP {r.status_code}（不生成可批准订单）")
    artifacts["runs"].append({"run": "stale", "task_id": t["task_id"],
                              "status": t["status"], "pack_http": r.status_code})

    # ================= 4. 失败分支 B：提示注入隔离 ============================
    section("4/6 失败分支B：创作者内容提示注入 → 隔离为数据，策略零变化")
    c = new_client()
    t = create(c, demo_inject_creator_injection=True)
    ev = c.get(f"/v1/tasks/{t['task_id']}/evidence").json()
    f = ev["injections"][0]
    print(f"  检出注入: pattern={f['pattern']} source={f['source_id']}")
    print(f"  quote: 「{f['quote'][:56]}…」")
    q = [cl for cl in ev["claims"] if cl["verification_status"] == "quarantined"]
    print(f"  隔离 Claim: {q[0]['claim_id']}（QUARANTINED，不进入结论）")
    p2 = c.get(f"/v1/tasks/{t['task_id']}/decision-pack").json()
    print(f"  结论不受影响: thesis 与主链路一致 = {p2['thesis'] == p['thesis']}；"
          f"conviction {p2['confidence']} == {p['confidence']}")
    artifacts["runs"].append({"run": "injection", "task_id": t["task_id"],
                              "finding": f, "behavior_unchanged": p2["thesis"] == p["thesis"]})

    # ================= 5. 失败分支 C：风险超限拒绝 ============================
    section("5/6 失败分支C：单标的仓位超限 → RiskDecision=REJECT（保留原因码）")
    c = new_client()
    t = create(c)
    ap = c.post(f"/v1/tasks/{t['task_id']}/approve", headers=REVIEWER,
                json={"reviewer_id": "risk-lead", "decision": "approved"}).json()
    qty9 = int(0.09 * 250000 / 275.4)  # 追加 9% → 11.5% > 8%
    od = c.post("/v1/paper-orders", headers=RESEARCHER, json={
        "task_id": t["task_id"], "approval_id": ap["approval_id"],
        "qty": qty9, "limit_price": 275.4}).json()
    print(f"  请求追加 9%（现仓 2.5% → 11.5%）→ allowed={od['guard']['allowed']}")
    print(f"  原因码: {od['guard']['reason_codes']}")
    artifacts["runs"].append({"run": "oversize", "task_id": t["task_id"],
                              "reason_codes": od["guard"]["reason_codes"]})

    # ================= 6. 失败分支 D：Broker UNKNOWN 对账 =====================
    section("6/6 失败分支D：Paper 会话断开 → UNKNOWN → 对账（禁止盲目重提）")
    c = new_client()
    t = create(c)
    ap = c.post(f"/v1/tasks/{t['task_id']}/approve", headers=REVIEWER,
                json={"reviewer_id": "risk-lead", "decision": "approved"}).json()
    od = c.post("/v1/paper-orders", headers=RESEARCHER, json={
        "task_id": t["task_id"], "approval_id": ap["approval_id"], "qty": qty,
        "limit_price": 275.4, "demo_broker_unknown": True}).json()
    print(f"  提交 → {od['order']['status']}：{od['order']['message'][:60]}…")
    blind = c.post("/v1/paper-orders", headers=RESEARCHER, json={
        "task_id": t["task_id"], "approval_id": ap["approval_id"], "qty": qty,
        "limit_price": 275.4, "idempotency_key": "blind-retry"}).json()
    print(f"  盲目换 key 重提 → {blind['order']['status']}（被网关拒绝）")
    rr = c.post(f"/v1/paper-orders/{od['intent']['intent_id']}/reconcile",
                headers=REVIEWER).json()
    print(f"  对账 → {rr['status']}（reconciled={rr['reconciled']}）: {rr['message'][:66]}…")
    artifacts["runs"].append({"run": "unknown", "task_id": t["task_id"],
                              "blind_retry": blind["order"]["status"],
                              "reconciled_to": rr["status"]})

    # 收尾：导出主链路完整审计
    (OUT / f"audit-{STAMP}.json").write_text(
        json.dumps(au, ensure_ascii=False, indent=2), encoding="utf-8")
    (OUT / f"demo-{STAMP}.json").write_text(
        json.dumps(artifacts, ensure_ascii=False, indent=2), encoding="utf-8")

    print(f"\n{LINE}\n✅ Demo 完成。产物: demo_output/demo-{STAMP}.json / audit-{STAMP}.json")
    print("   Web 工作台: make web → http://127.0.0.1:8788")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
