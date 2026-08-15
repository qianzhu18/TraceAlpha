"""control-plane：Web API、任务状态、报告、Skill 管理、审批、审计查询（方案 §5.1）。

权限边界：无券商凭据；不能绕过 Policy Guard。
"""

from .main import app

__all__ = ["app"]
