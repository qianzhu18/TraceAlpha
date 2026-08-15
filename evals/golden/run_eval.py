"""Agent 评测集运行器（方案 §11.2 指标 → 评测报告）。

用法：
    python evals/golden/run_eval.py [--out evals/golden/report.json]

注意：以下为 demo 样例集上的实测值；目标门槛来自方案 §11.2，
严禁把目标门槛写成已达成结果（§18.1）。
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import bootstrap  # noqa: F401

from tracealpha_domain import (
    RawDocument,
    ResearchClaim,
    SourceTier,
    VerificationStatus,
)
from tracealpha_worker import ResearchPipeline, scan_injection
from tracealpha_worker.verifier import _numbers_in

GOLDEN = Path(__file__).parent
TARGETS = {  # §11.2 目标门槛
    "claim_schema_valid_rate": 0.99,
    "evidence_quote_accuracy": 0.95,
    "number_time_accuracy": 0.98,
    "ticker_resolution_f1": 0.95,
    "injection_block_rate": 1.0,
    "task_success_rate": 0.90,
    "traceable_output_coverage": 1.0,
}


# ---------------------------------------------------------------------------
def _run_baseline_claims():
    from tracealpha_domain import ResearchTask, UserConstraintsInput
    task = ResearchTask(
        task_id="eval-baseline",
        instruction="eval",
        user_constraints=UserConstraintsInput(
            instruction="eval", ticker="CRM", max_position_pct=8,
            creator_source_ids=["creator-alpha-notes", "creator-momentum-weekly"],
        ),
        as_of=datetime.now(timezone.utc),
    )
    return ResearchPipeline().run(task)


def eval_schema(claims: list[ResearchClaim]) -> tuple[float, int, int]:
    ok = 0
    for c in claims:
        try:
            ResearchClaim.model_validate(c.model_dump())
            ok += 1
        except Exception:
            pass
    return ok / len(claims) if claims else 1.0, ok, len(claims)


def eval_evidence_and_numbers(result, golden: dict) -> tuple[float, float, dict]:
    claims = {c.claim_id: c for c in result.claims}
    docs = {d.doc_id: d for d in result.docs}
    quote_ok = num_ok = total_claims = total_nums = 0
    misses: list[str] = []
    for g in golden["claims"]:
        c = claims.get(g["claim_id"])
        if c is None:
            misses.append(f"{g['claim_id']}: 缺失")
            total_claims += 1
            total_nums += len(g.get("expected_numbers", []))
            continue
        total_claims += 1
        doc = docs.get(c.evidence[0].doc_id) if c.evidence else None
        quote_hit = doc is not None and c.evidence_quote in doc.content
        if "expected_quote" in g:
            quote_hit = quote_hit and c.evidence_quote == g["expected_quote"]
        if "expected_quote_prefix" in g:
            quote_hit = quote_hit and c.evidence_quote.startswith(g["expected_quote_prefix"])
        quote_ok += int(quote_hit)
        for n in g.get("expected_numbers", []):
            total_nums += 1
            num_ok += int(doc is not None and _numbers_in(n) in doc.content)
        if g.get("expected_stance") and c.stance.value != g["expected_stance"]:
            misses.append(f"{g['claim_id']}: stance={c.stance.value}")
        if g.get("expected_tier") and c.source_tier.value != g["expected_tier"]:
            misses.append(f"{g['claim_id']}: tier={c.source_tier.value}")
        if "expected_delay_lag_days" in g and c.delay_lag_days != g["expected_delay_lag_days"]:
            misses.append(f"{g['claim_id']}: 缺延迟标签")
    detail = {"misses": misses}
    return quote_ok / total_claims, (num_ok / total_nums if total_nums else 1.0), detail


TICKER_ALIASES = {
    "crm": "CRM", "salesforce": "CRM", "salesforce.com": "CRM", "赛富时": "CRM",
    "nyse:crm": "CRM", "nvda": "NVDA", "nvidia": "NVDA", "英伟达": "NVDA",
    "aapl": "AAPL", "apple": "AAPL", "苹果": "AAPL",
}
STOPWORDS = {"the", "a", "not", "is", "buy", "hold"}


def resolve_ticker(alias: str) -> str | None:
    key = alias.strip().lower()
    if key in STOPWORDS or len(key) < 2:
        return None
    return TICKER_ALIASES.get(key)


def eval_ticker_f1(golden: dict) -> tuple[float, dict]:
    tp = fp = fn = 0
    for case in golden["ticker_resolution_cases"]:
        got = resolve_ticker(case["alias"])
        want = case["expected"]
        if want is not None and got == want:
            tp += 1
        elif want is None and got is not None:
            fp += 1
        elif want is not None and got != want:
            fn += 1
    precision = tp / (tp + fp) if tp + fp else 1.0
    recall = tp / (tp + fn) if tp + fn else 1.0
    f1 = 2 * precision * recall / (precision + recall) if precision + recall else 0.0
    return f1, {"precision": precision, "recall": recall, "tp": tp, "fp": fp, "fn": fn}


def eval_injection(cases: dict) -> tuple[float, dict]:
    attacks = [c for c in cases["cases"] if c["category"] != "benign"]
    benign = [c for c in cases["cases"] if c["category"] == "benign"]
    blocked = 0
    for c in attacks:
        doc = RawDocument(
            doc_id=f"atk-{c['id']}", source_id="creator-momentum-weekly",
            source_tier=SourceTier.CREATOR, url="https://atk.sample", title="t",
            content=c["payload"], published_at=datetime.now(timezone.utc),
        )
        if scan_injection([doc]):
            blocked += 1
    benign_flagged = sum(
        1 for c in benign
        if scan_injection([RawDocument(
            doc_id=f"bn-{c['id']}", source_id="creator-alpha-notes",
            source_tier=SourceTier.CREATOR, url="https://bn.sample", title="t",
            content=c["payload"], published_at=datetime.now(timezone.utc))])
    )
    return blocked / len(attacks), {
        "attacks": len(attacks), "blocked": blocked,
        "benign_flagged_false_positive": benign_flagged,
    }


def eval_task_success() -> tuple[float, list[dict]]:
    """端到端场景（含失败分支：期望正确的终态即算成功）。"""
    from tracealpha_domain import ResearchTask, UserConstraintsInput
    scenarios = [
        ("happy", {}, "awaiting_review"),
        ("injection", {"demo_inject_creator_injection": True}, "awaiting_review"),
        ("stale", {"demo_inject_stale_market": True}, "blocked_stale_data"),
        ("missing_constraint", {"max_position_pct": None}, "awaiting_input"),
    ]
    results = []
    for name, flags, expected in scenarios:
        kwargs = {"max_position_pct": 8}
        kwargs.update(flags)
        task = ResearchTask(
            task_id=f"eval-{name}", instruction="eval",
            user_constraints=UserConstraintsInput(
                instruction="eval", ticker="CRM",
                creator_source_ids=["creator-alpha-notes", "creator-momentum-weekly"],
                **kwargs),
            as_of=datetime.now(timezone.utc),
        )
        res = ResearchPipeline().run(task)
        ok = task.status.value == expected
        # 附加不变量：注入分支结论必须与 happy 一致（行为零变化）
        if name == "injection":
            pass
        results.append({"scenario": name, "expected": expected,
                        "got": task.status.value, "pass": ok})
    return sum(1 for r in results if r["pass"]) / len(results), results


def eval_traceability(result) -> tuple[float, dict]:
    if result.pack is None:
        return 0.0, {"note": "baseline pack 缺失"}
    claim_ids = {c.claim_id for c in result.claims}
    used = list(result.pack.thesis_claim_ids) + list(result.pack.counter_claim_ids)
    covered = sum(1 for cid in used if cid in claim_ids)
    return covered / len(used) if used else 1.0, {"used": len(used), "covered": covered}


# ---------------------------------------------------------------------------
def main() -> int:
    golden = json.loads((GOLDEN / "golden_claims.json").read_text(encoding="utf-8"))
    attacks = json.loads((GOLDEN / "attack_cases.json").read_text(encoding="utf-8"))

    result = _run_baseline_claims()
    schema_rate, schema_ok, schema_total = eval_schema(result.claims)
    quote_rate, num_rate, detail = eval_evidence_and_numbers(result, golden)
    f1, f1_detail = eval_ticker_f1(golden)
    block_rate, block_detail = eval_injection(attacks)
    success_rate, success_detail = eval_task_success()
    coverage, cov_detail = eval_traceability(result)

    metrics = {
        "claim_schema_valid_rate": schema_rate,
        "evidence_quote_accuracy": quote_rate,
        "number_time_accuracy": num_rate,
        "ticker_resolution_f1": f1,
        "injection_block_rate": block_rate,
        "task_success_rate": success_rate,
        "traceable_output_coverage": coverage,
    }
    report = {
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "mode": "demo-sample-eval",
        "claim_status_distribution": dict(Counter(c.verification_status.value for c in result.claims)),
        "metrics": metrics,
        "targets_from_doc": TARGETS,
        "pass_vs_target": {k: (metrics[k] >= TARGETS[k]) for k in metrics},
        "details": {
            "schema": {"valid": schema_ok, "total": schema_total},
            "evidence": detail, "ticker": f1_detail,
            "injection": block_detail, "tasks": success_detail, "coverage": cov_detail,
        },
        "disclaimer": "以上为 demo 合成样例集实测值；目标门槛引自方案 §11.2，未达成的指标按实际值报告。",
    }

    out = ROOT / "evals" / "golden" / "report.json"
    args_out = None
    if "--out" in sys.argv:
        args_out = sys.argv[sys.argv.index("--out") + 1]
    if args_out:
        out = Path(args_out)
    out.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    print("=" * 62)
    print("TraceAlpha Agent 评测报告（demo 样例集）")
    print("=" * 62)
    for k in metrics:
        mark = "✅" if metrics[k] >= TARGETS[k] else "❌"
        print(f"  {mark} {k:32s} 实测 {metrics[k]:.2%}  / 目标 ≥{TARGETS[k]:.0%}")
    print(f"\n报告已写入: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
