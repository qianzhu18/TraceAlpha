"""MockBroker（方案 §15：现场无券商会话时稳定复现完整链路）。

- 幂等：相同 idempotency_key 直接返回既有结果，绝不重复提交（§7.2）；
- UNKNOWN 分支：会话断开 → 状态 UNKNOWN → 先对账再决定是否重试，
  对账结论由 idempotency_key 哈希确定性决定（可复现演示）；
- 禁止盲目重试：存在未对账 UNKNOWN 时，新 key 的重复订单被拒绝。
"""

from __future__ import annotations

import hashlib
from datetime import datetime, timezone
from enum import Enum

from tracealpha_domain import AuditEvent, OrderStatus, PaperOrderIntent, PaperOrderResult


class BrokerMode(str, Enum):
    NORMAL = "normal"
    FORCE_UNKNOWN = "force_unknown"   # 演示：会话断开


SLIPPAGE_BPS = 5.0
COMMISSION_PER_SHARE = 0.005
COMMISSION_MIN = 1.0


def _now() -> datetime:
    return datetime.now(timezone.utc)


class MockBroker:
    def __init__(self) -> None:
        self.mode: BrokerMode = BrokerMode.NORMAL
        self._results: dict[str, PaperOrderResult] = {}          # by idempotency_key
        self._intents: dict[str, PaperOrderIntent] = {}
        self._unknown_keys: set[str] = set()
        self.audit: list[AuditEvent] = []
        self.fills_log: list[dict] = []

    # ------------------------------------------------------------------
    def submit(self, intent: PaperOrderIntent, audit_task_id: str | None = None) -> PaperOrderResult:
        # 幂等：同 key 直接复用既有结果，绝不重复提交（§7.2）。
        # 唯一例外：对账确认『从未到达网关』(CANCELLED+reconciled) 的 key，
        # 允许用同一 key 安全重提一次。
        existing = self._results.get(intent.idempotency_key)
        if existing is not None and not (
            existing.status == OrderStatus.CANCELLED and existing.reconciled
        ):
            self._emit(audit_task_id, "broker_idempotent_replay",
                       f"order/{intent.intent_id}", {"key": intent.idempotency_key})
            return existing
        if existing is not None:  # CANCELLED+reconciled：清除缓存后按新提交处理
            self._results.pop(intent.idempotency_key, None)
            self._unknown_keys.discard(intent.idempotency_key)

        # 禁止盲目重试：同标的已有未对账 UNKNOWN 时拒绝新 key 提交
        for key in self._unknown_keys:
            prior = self._intents.get(key)
            if prior is not None and prior.ticker == intent.ticker and key != intent.idempotency_key:
                result = PaperOrderResult(
                    intent_id=intent.intent_id,
                    idempotency_key=intent.idempotency_key,
                    status=OrderStatus.REJECTED_GATEWAY,
                    message="存在未对账的 UNKNOWN 订单：必须先 reconcile 再决定是否重试（禁止盲目重复提交）",
                )
                self._results[intent.idempotency_key] = result
                self._emit(audit_task_id, "broker_rejected_blind_retry",
                           f"order/{intent.intent_id}", {"ticker": intent.ticker})
                return result

        self._intents[intent.idempotency_key] = intent
        now = _now()
        if self.mode == BrokerMode.FORCE_UNKNOWN:
            result = PaperOrderResult(
                intent_id=intent.intent_id,
                idempotency_key=intent.idempotency_key,
                status=OrderStatus.UNKNOWN,
                message="paper gateway session disconnected：订单状态未知。先对账（reconcile），再决定是否重试。",
                submitted_at=now,
            )
            self._unknown_keys.add(intent.idempotency_key)
            self._results[intent.idempotency_key] = result
            intent.status = OrderStatus.UNKNOWN
            self._emit(audit_task_id, "broker_session_disconnected",
                       f"order/{intent.intent_id}", {"key": intent.idempotency_key})
            return result

        fill_price = round(intent.limit_price * (1 + SLIPPAGE_BPS / 10000), 2)
        commission = round(max(COMMISSION_MIN, COMMISSION_PER_SHARE * intent.qty), 2)
        result = PaperOrderResult(
            intent_id=intent.intent_id,
            idempotency_key=intent.idempotency_key,
            status=OrderStatus.FILLED,
            filled_qty=intent.qty,
            avg_fill_price=fill_price,
            commission=commission,
            message="MockBroker 模拟成交（paper-only）",
            submitted_at=now,
            updated_at=now,
        )
        self._results[intent.idempotency_key] = result
        intent.status = OrderStatus.FILLED
        self.fills_log.append({
            "ticker": intent.ticker, "qty": intent.qty, "price": fill_price,
            "commission": commission, "at": now.isoformat(),
        })
        self._emit(audit_task_id, "broker_filled", f"order/{intent.intent_id}",
                   {"qty": intent.qty, "price": fill_price, "commission": commission})
        return result

    # ------------------------------------------------------------------
    def reconcile(self, intent_id: str, audit_task_id: str | None = None) -> PaperOrderResult:
        """UNKNOWN 对账：结论由 key 哈希确定性决定（demo 可复现）。

        偶数哈希 → 网关在断开前已接受并成交（FILLED）；
        奇数哈希 → 订单从未到达网关（CANCELLED，可用同 key 安全重提）。
        """
        for key, result in self._results.items():
            if self._intents[key].intent_id != intent_id:
                continue
            if result.status != OrderStatus.UNKNOWN:
                return result
            digest = hashlib.sha256(key.encode()).hexdigest()
            reached_gateway = int(digest[:8], 16) % 2 == 0
            if reached_gateway:
                result.status = OrderStatus.FILLED
                result.reconciled = True
                result.message = "对账完成：断开前网关已接受订单，确认成交。"
                intent = self._intents[key]
                fill_price = round(intent.limit_price * (1 + SLIPPAGE_BPS / 10000), 2)
                result.filled_qty = intent.qty
                result.avg_fill_price = fill_price
                result.commission = round(max(COMMISSION_MIN, COMMISSION_PER_SHARE * intent.qty), 2)
                intent.status = OrderStatus.FILLED
                self._emit(audit_task_id, "broker_reconciled_filled", f"order/{intent_id}", {"key": key})
            else:
                result.status = OrderStatus.CANCELLED
                result.reconciled = True
                result.message = "对账完成：订单从未到达网关；可用相同 idempotency_key 安全重提一次。"
                self._intents[key].status = OrderStatus.CANCELLED
                self._emit(audit_task_id, "broker_reconciled_cancelled", f"order/{intent_id}", {"key": key})
            self._unknown_keys.discard(key)
            return result
        raise KeyError(f"intent {intent_id} 不存在")

    def get(self, intent_id: str) -> PaperOrderResult:
        for key, result in self._results.items():
            if self._intents[key].intent_id == intent_id:
                return result
        raise KeyError(f"intent {intent_id} 不存在")

    def _emit(self, task_id: str | None, action: str, obj: str, payload: dict) -> None:
        self.audit.append(AuditEvent(
            event_id=f"broker-au{len(self.audit)+1:03d}",
            task_id=task_id, actor="system:paper_gateway", action=action,
            object_ref=obj, payload=payload,
        ))
