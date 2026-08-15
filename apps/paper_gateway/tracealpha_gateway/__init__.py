"""paper-gateway：MockBroker + Policy Guard（方案 §13）。

Paper-only；人工确认门；独立风险快照；订单状态与对账。
"""

from .guard import PolicyGuard, GuardVerdict, RISK_LIMITS
from .broker import MockBroker, BrokerMode

__all__ = ["PolicyGuard", "GuardVerdict", "RISK_LIMITS", "MockBroker", "BrokerMode"]
