"""Policy Guard（方案 §13.1 人工确认门 / §13.2 模拟风险阈值）。

规则全部为确定性代码（§7.1：禁止 LLM 口算或修改阈值）：
- 只接受带 reviewer_id、approved_at、snapshot_hash 的有效批准；
- 数据/版本变化使旧批准失效；
- 单笔风险、单标的、行业、总仓位/现金、回撤治理阈值；
- 数据过期 fail closed，不生成可批准订单。
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone

from tracealpha_domain import (
    Approval,
    ApprovalDecision,
    DecisionPack,
    PaperOrderIntent,
    RiskCheck,
    RiskDecision,
)
from tracealpha_connectors import PortfolioSnapshot

# §13.2 初始模拟风险阈值（演示治理阈值，不是回撤保证）
RISK_LIMITS = {
    "single_trade_risk_max_pct_nav": 0.35,   # 单笔风险 ≤ 模拟 NAV 0.35%
    "single_name_max_pct": 8.0,              # 单标的权重 ≤ 8%
    "industry_max_pct": 25.0,                # 行业权重 ≤ 25%
    "total_exposure_max_pct": 80.0,          # 总仓位 ≤ 80%
    "cash_min_pct": 20.0,                    # 现金 ≥ 20%
    "drawdown_warn_pct": 6.0,
    "drawdown_derisk_pct": 8.0,
    "drawdown_kill_pct": 10.0,
    "market_snapshot_max_age_hours": 24,     # 行情快照新鲜度（fail closed）
}

SOFTWARE_SECTOR = "Software - Applications"


@dataclass
class GuardVerdict:
    allowed: bool
    decision: RiskDecision = RiskDecision.PASS
    checks: list[RiskCheck] = field(default_factory=list)
    reason_codes: list[str] = field(default_factory=list)
    adjusted_qty: float | None = None
    messages: list[str] = field(default_factory=list)


class PolicyGuard:
    def __init__(self, portfolio: PortfolioSnapshot, approvals: dict[str, Approval],
                 packs: dict[str, DecisionPack], market_snapshots: dict[str, dict]):
        self.portfolio = portfolio
        self._approvals = approvals
        self._packs = packs
        self._market_snapshots = market_snapshots  # task_id -> snapshot dict

    # ------------------------------------------------------------------
    def check_approval(self, task_id: str, approval_id: str, now: datetime | None = None) -> list[str]:
        """人工确认门：批准必须存在、approved、未失效、快照哈希与当前 Pack 一致。"""
        now = now or datetime.now(timezone.utc)
        errors: list[str] = []
        approval = self._approvals.get(approval_id)
        if approval is None or approval.task_id != task_id:
            return [f"approval_not_found: {approval_id}"]
        if approval.decision != ApprovalDecision.APPROVED:
            errors.append(f"approval_not_approved: {approval.decision.value}")
        if approval.invalidated:
            errors.append(f"approval_invalidated: {approval.invalidated_reason}")
        pack = self._packs.get(task_id)
        if pack is None:
            errors.append("decision_pack_not_found")
        elif approval.snapshot_hash != pack.snapshot_hash:
            errors.append(
                "approval_stale_snapshot: 数据/模型/Skill/策略版本已变化，旧批准失效，必须重新审核"
            )
        if (now - approval.approved_at) > timedelta(hours=4):
            errors.append("approval_expired: 超过 4 小时演示有效期")
        return errors

    # ------------------------------------------------------------------
    def evaluate_order(
        self,
        intent: PaperOrderIntent,
        atr_pct: float,
        market_as_of: datetime,
        now: datetime | None = None,
    ) -> GuardVerdict:
        now = now or datetime.now(timezone.utc)
        checks: list[RiskCheck] = []
        reasons: list[str] = []
        msgs: list[str] = []

        def add(rule: str, limit: str, observed: str, passed: bool,
                decision: RiskDecision = RiskDecision.PASS, code: str | None = None) -> None:
            checks.append(RiskCheck(
                check_id=f"RC-{len(checks)+1:02d}", rule=rule, limit_value=limit,
                observed_value=observed, passed=passed, decision=decision, reason_code=code,
            ))
            if not passed and code:
                reasons.append(code)

        # 0) 数据新鲜度 fail closed（§13.2 最后一行）
        age_hours = (now - market_as_of).total_seconds() / 3600
        fresh = age_hours <= RISK_LIMITS["market_snapshot_max_age_hours"]
        add("market_snapshot_freshness", f"≤{RISK_LIMITS['market_snapshot_max_age_hours']}h",
            f"{age_hours:.1f}h", fresh,
            RiskDecision.REJECT, None if fresh else "stale_market_data")
        if not fresh:
            msgs.append("行情快照过期：fail closed，不生成可批准订单")

        # 1) 单笔风险 = 订单金额 × ATR% ≤ 0.35% NAV
        order_value = intent.qty * intent.limit_price
        risk_amount = order_value * (atr_pct / 100.0)
        nav = self.portfolio.nav_usd
        risk_pct_nav = 100.0 * risk_amount / nav
        ok_risk = risk_pct_nav <= RISK_LIMITS["single_trade_risk_max_pct_nav"]
        add("single_trade_risk", f"≤{RISK_LIMITS['single_trade_risk_max_pct_nav']}% NAV",
            f"{risk_pct_nav:.3f}% NAV", ok_risk,
            RiskDecision.REJECT if not ok_risk else RiskDecision.PASS,
            None if ok_risk else "single_trade_risk_exceeded")

        # 2) 单标的权重
        cur = self.portfolio.weight_of(intent.ticker)
        add_pct = 100.0 * order_value / nav
        new_weight = cur + add_pct
        ok_name = new_weight <= RISK_LIMITS["single_name_max_pct"] + 1e-9
        add("single_name_weight", f"≤{RISK_LIMITS['single_name_max_pct']}%",
            f"{cur:.1f}%+{add_pct:.1f}%={new_weight:.1f}%", ok_name,
            RiskDecision.REJECT if not ok_name else RiskDecision.PASS,
            None if ok_name else "single_name_cap_exceeded")

        # 3) 行业权重
        sector_w = self.portfolio.sector_weight(SOFTWARE_SECTOR, exclude=intent.ticker)
        new_sector = sector_w + new_weight
        ok_ind = new_sector <= RISK_LIMITS["industry_max_pct"] + 1e-9
        add("industry_weight", f"≤{RISK_LIMITS['industry_max_pct']}%",
            f"{sector_w:.1f}%+{new_weight:.1f}%={new_sector:.1f}%", ok_ind,
            RiskDecision.REJECT if not ok_ind else RiskDecision.PASS,
            None if ok_ind else "industry_cap_exceeded")

        # 4) 总仓位 / 现金
        new_total = self.portfolio.total_exposure_pct + add_pct
        ok_total = new_total <= RISK_LIMITS["total_exposure_max_pct"] + 1e-9
        add("total_exposure", f"≤{RISK_LIMITS['total_exposure_max_pct']}%", f"{new_total:.1f}%", ok_total,
            RiskDecision.REJECT if not ok_total else RiskDecision.PASS,
            None if ok_total else "total_exposure_cap_exceeded")
        new_cash = self.portfolio.cash_pct - add_pct
        ok_cash = new_cash >= RISK_LIMITS["cash_min_pct"] - 1e-9
        add("cash_floor", f"≥{RISK_LIMITS['cash_min_pct']}%", f"{new_cash:.1f}%", ok_cash,
            RiskDecision.REJECT if not ok_cash else RiskDecision.PASS,
            None if ok_cash else "cash_floor_breached")

        # 5) 回撤治理（预警 / 强制去风险 / Kill Switch）
        dd = self.portfolio.current_drawdown_pct
        if dd >= RISK_LIMITS["drawdown_kill_pct"]:
            add("drawdown_kill_switch", f"<{RISK_LIMITS['drawdown_kill_pct']}%", f"{dd:.1f}%", False,
                RiskDecision.REJECT, "kill_switch_engaged")
            msgs.append("回撤触发 Kill Switch：全部新增风险被拒绝")
        elif dd >= RISK_LIMITS["drawdown_derisk_pct"]:
            add("drawdown_derisk", f"<{RISK_LIMITS['drawdown_derisk_pct']}%", f"{dd:.1f}%", False,
                RiskDecision.SHRINK, "drawdown_derisk")
            msgs.append("回撤进入强制去风险区：新增仓位减半")
        elif dd >= RISK_LIMITS["drawdown_warn_pct"]:
            add("drawdown_warn", f"<{RISK_LIMITS['drawdown_warn_pct']}%", f"{dd:.1f}%", False,
                RiskDecision.PASS, None)
            msgs.append("回撤预警：人工确认界面必须提示")
        else:
            add("drawdown", f"<{RISK_LIMITS['drawdown_warn_pct']}%", f"{dd:.1f}%", True)

        # 汇总裁决
        if any(c.reason_code == "kill_switch_engaged" for c in checks) or reasons:
            if any(c.decision == RiskDecision.REJECT for c in checks):
                return GuardVerdict(False, RiskDecision.REJECT, checks, reasons, None, msgs)
        shrink_qty = None
        if any(c.decision == RiskDecision.SHRINK for c in checks):
            shrink_qty = round(intent.qty / 2, 4)
            msgs.append(f"强制去风险：订单缩减为 {shrink_qty} 股")
        return GuardVerdict(True, RiskDecision.SHRINK if shrink_qty else RiskDecision.PASS,
                            checks, [], shrink_qty, msgs)
