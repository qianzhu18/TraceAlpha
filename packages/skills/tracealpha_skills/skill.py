"""Skill manifest、验证器与确定性信号计算（demo 实现）。

- manifest 声明 source_id（必须在 Rights Registry 通过 review）、版本、
  风格统计、权重上限、漂移状态；
- 离线包安装 + 签名校验（demo 用内容哈希模拟）；
- compute_signal 只消费已验证 Claim 与特征，输出带 expiry 的 Signal；
- 任何 skill 都拿不到下单工具或券商凭据。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator

from tracealpha_domain import Horizon, Signal, Stance, VerificationStatus

SKILLS_DIR = Path(__file__).resolve().parent


class SkillManifest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    skill_id: str
    source_id: str
    skill_version: str
    rights_status_required: str = "approved"
    style: dict[str, Any] = Field(default_factory=dict)
    trigger_rules: dict[str, Any] = Field(default_factory=dict)
    max_weight_pct: float = Field(2.0, ge=0, le=5)
    drift_status: str = "ok"                      # ok / watch / halted
    halt_reason: str | None = None
    drift_note: str | None = None
    backtest_note: str | None = None
    signature: str = ""                            # demo: sha256(content)[:16]
    installed_offline: bool = True

    @model_validator(mode="after")
    def _sign(self) -> "SkillManifest":
        if not self.signature:
            payload = json.dumps(
                {
                    "skill_id": self.skill_id,
                    "source_id": self.source_id,
                    "skill_version": self.skill_version,
                    "style": self.style,
                    "trigger_rules": self.trigger_rules,
                },
                ensure_ascii=False,
                sort_keys=True,
            )
            import hashlib

            self.signature = hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]
        return self


class SkillError(RuntimeError):
    pass


class SkillValidator:
    """POST /v1/skills/validate 的核心：安装前校验 manifest 与安全契约。"""

    REQUIRED_KEYS = ("skill_id", "source_id", "skill_version", "style", "trigger_rules")

    def validate_manifest(self, manifest: dict[str, Any], registry: Any) -> list[str]:
        errors: list[str] = []
        for key in self.REQUIRED_KEYS:
            if key not in manifest:
                errors.append(f"缺少必填字段: {key}")
        if errors:
            return errors
        try:
            m = SkillManifest(**manifest)
        except Exception as exc:  # pydantic 校验失败
            return [f"manifest Schema 非法: {exc}"]
        # 安全契约：不得声明任何执行类能力
        forbidden = ("order_tool", "network", "filesystem", "broker_credential", "dynamic_exec")
        for cap in forbidden:
            if cap in json.dumps(manifest):
                errors.append(f"安全契约违规: manifest 声明了禁止能力 {cap}")
        # rights 硬门槛
        try:
            registry.require_approved(m.source_id)
        except Exception as exc:
            errors.append(f"rights gate: {exc}")
        if m.drift_status == "halted":
            errors.append(f"skill 处于 halted 漂移状态，禁止安装/启用: {m.halt_reason or ''}")
        return errors


def load_example_skills() -> list[SkillManifest]:
    manifests: list[SkillManifest] = []
    for path in sorted((SKILLS_DIR / "bundles").glob("*.json")):
        with open(path, encoding="utf-8") as f:
            manifests.append(SkillManifest(**json.load(f)))
    return manifests


def compute_signal(
    manifest: SkillManifest,
    instrument: str,
    claims: list[Any],
    market_snapshot: Any,
    as_of,
) -> Signal:
    """确定性信号：结合创作者当前明确观点 Claim 与风格触发条件。

    只消费已验证（VERIFIED）的观点 Claim 与行情快照；
    demo 规则（可解释、可回测）：
    - 漂移 halted → 输出 flat 信号并标记；
    - 有当前看多观点 + 价格在 add_zone 内或突破 breakout_above → long；
    - 未触发条件 → flat，并说明缺什么。
    """
    import datetime as _dt

    rules = manifest.trigger_rules
    view_claims = [
        c for c in claims
        if getattr(c, "source_id", "") == manifest.source_id
        and getattr(c, "verification_status", VerificationStatus.VERIFIED)
        in (VerificationStatus.VERIFIED,)
    ]
    price = getattr(market_snapshot, "last_price", None)
    add_zone = rules.get("add_zone", [])
    direction = "flat"
    strength = 0.0
    rationale = "未找到该来源的已验证当前观点 Claim"
    evidence_ids: list[str] = []
    if view_claims:
        c = view_claims[0]
        evidence_ids = [c.claim_id]
        in_zone = bool(add_zone) and add_zone[0] <= price <= add_zone[1]
        wants_breakout = rules.get("breakout_above")
        broke_out = wants_breakout is not None and price > wants_breakout
        if c.stance == Stance.SUPPORT and (in_zone or broke_out):
            direction = "long"
            momentum = float(manifest.style.get("momentum_bias", 0.0))
            strength = round(min(0.9, 0.5 * float(c.confidence) + 0.4 * max(momentum, 0.1)), 2)
            rationale = (
                f"来源当前明确看多且价格触发条件满足（in_zone={in_zone}, breakout={broke_out}）；"
                f"风格动量偏置 {momentum}，观点置信度 {c.confidence}"
            )
        else:
            rationale = (
                f"来源观点 stance={c.stance.value}，但价格 {price} 未落在加仓区间 {add_zone} "
                f"或突破位 {wants_breakout}，按风格规则保持 flat"
            )
    drift = manifest.drift_status if manifest.drift_status != "halted" else "halted"
    if manifest.drift_status == "halted":
        direction, strength = "flat", 0.0
        rationale = f"Skill 已因漂移停用: {manifest.halt_reason}"
    horizon_days = int(float(manifest.style.get("median_holding_days", 30)))
    return Signal(
        source_id=manifest.source_id,
        skill_version=manifest.skill_version,
        instrument=instrument,
        direction=direction,  # type: ignore[arg-type]
        strength=strength,
        max_weight_pct=manifest.max_weight_pct,
        rationale=rationale,
        evidence_claim_ids=evidence_ids,
        valid_from=as_of,
        expires_at=as_of + _dt.timedelta(days=min(horizon_days, 10)),
        drift_status=drift,  # type: ignore[arg-type]
    )
