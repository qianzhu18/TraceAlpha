"""Source Connector（方案 §9 / §20 Source Connector Protocol）。

演示实现：只读、受限、无副作用；从固定样例包加载数据并按点时原则
把相对时间偏移物化为绝对时间戳（锚定任务 as_of），保证任何时候运行
Demo 行为一致、可复现。
"""

from .registry import RightsRegistry, RightsError, SAMPLE_DIR
from .connectors import (
    SecConnector,
    MarketConnector,
    NewsConnector,
    CreatorConnector,
    MarketFeatures,
    MarketSnapshot,
    PortfolioSnapshot,
    load_portfolio_snapshot,
)

__all__ = [
    "RightsRegistry",
    "RightsError",
    "SAMPLE_DIR",
    "SecConnector",
    "MarketConnector",
    "NewsConnector",
    "CreatorConnector",
    "MarketFeatures",
    "MarketSnapshot",
    "PortfolioSnapshot",
    "load_portfolio_snapshot",
]
