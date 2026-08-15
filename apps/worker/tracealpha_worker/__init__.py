"""research-worker：采集、解析、抽取、验证与决策组装（方案 §6 Agent 职责）。

编排原则：可控任务编排 + 证据链，而不是让多 Agent 自由讨论后直接交易。
"""

from .pipeline import ResearchPipeline, PipelineResult
from .injection import scan_injection

__all__ = ["ResearchPipeline", "PipelineResult", "scan_injection"]
