"""Data Rights Registry（方案 §9.1）。

Rights 状态不是文档备注，而是采集任务和 Demo 导出的硬门槛：
未通过 review 的来源不得进入可展示证据。
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

SAMPLE_DIR = Path(__file__).resolve().parents[3] / "examples" / "demo_crm"


class RightsError(RuntimeError):
    """来源未登记或未通过 rights review，禁止采集/展示。"""


class RightsRegistry:
    def __init__(self, data: dict[str, Any]):
        self._sources: dict[str, dict[str, Any]] = data.get("sources", {})

    @classmethod
    def load(cls, sample_dir: Path = SAMPLE_DIR) -> "RightsRegistry":
        with open(sample_dir / "rights_registry.json", encoding="utf-8") as f:
            return cls(json.load(f))

    def get(self, source_id: str) -> dict[str, Any]:
        record = self._sources.get(source_id)
        if record is None:
            raise RightsError(f"source_id={source_id} 未在 Rights Registry 登记，禁止采集")
        return record

    def require_approved(self, source_id: str) -> dict[str, Any]:
        record = self.get(source_id)
        if record.get("status") != "approved":
            raise RightsError(
                f"source_id={source_id} rights status={record.get('status')}，"
                "未通过 review 的来源不得进入可展示证据"
            )
        return record

    def allows(self, source_id: str, use: str) -> bool:
        try:
            record = self.require_approved(source_id)
        except RightsError:
            return False
        return use in record.get("allowed_use", [])

    def all_sources(self) -> dict[str, dict[str, Any]]:
        return dict(self._sources)
