"""只读数据连接器：SEC / 行情 / 新闻 / 创作者内容（方案 §9 数据源与授权策略）。

- 全部为只读、allowlist 受限工具；外部内容一律 untrusted；
- 时间戳按任务 as_of 物化（published/available/retrieved 三元组）；
- 新闻按 7 日窗口做点时过滤；
- 13F 类滞后披露显式携带 delay_lag_days。
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from pydantic import BaseModel, ConfigDict

from tracealpha_domain import RawDocument, SourceTier
from .registry import RightsRegistry, RightsError

SAMPLE_DIR = Path(__file__).resolve().parents[3] / "examples" / "demo_crm"

SEC_SOURCE = "sec-edgar"
IR_SOURCE = "crm-ir"
MARKET_SOURCE = "marketdata-sample"
NEWS_SOURCE = "news-rss-sample"
CREATOR_SOURCES = ("creator-alpha-notes", "creator-momentum-weekly")


class _ConnectorModel(BaseModel):
    model_config = ConfigDict(extra="forbid")


class MarketFeatures(_ConnectorModel):
    trend_4w_pct: float
    rsi14: float
    atr14: float
    atr_pct: float
    avg_dollar_volume_musd: float
    support: float
    resistance: float
    above_20dma: bool
    relative_strength_vs_spy_1m_pct: float


class MarketSnapshot(_ConnectorModel):
    ticker: str
    last_price: float
    prev_close: float
    change_pct_1d: float
    as_of: datetime
    source_id: str = MARKET_SOURCE
    features: MarketFeatures


class PortfolioPosition(_ConnectorModel):
    ticker: str
    sector: str
    weight_pct: float


class PortfolioSnapshot(_ConnectorModel):
    account: str
    nav_usd: float
    peak_nav_usd: float
    current_drawdown_pct: float
    cash_pct: float
    positions: list[PortfolioPosition]

    def weight_of(self, ticker: str) -> float:
        return next((p.weight_pct for p in self.positions if p.ticker == ticker), 0.0)

    def sector_weight(self, sector: str, exclude: str | None = None) -> float:
        return sum(p.weight_pct for p in self.positions if p.sector == sector and p.ticker != exclude)

    @property
    def total_exposure_pct(self) -> float:
        return sum(p.weight_pct for p in self.positions)


def load_portfolio_snapshot(sample_dir: Path = SAMPLE_DIR) -> PortfolioSnapshot:
    with open(sample_dir / "portfolio_sample.json", encoding="utf-8") as f:
        data = json.load(f)
    return PortfolioSnapshot(
        account=data["meta"]["account"],
        nav_usd=data["meta"]["nav_usd"],
        peak_nav_usd=data["meta"]["peak_nav_usd"],
        current_drawdown_pct=data["meta"]["current_drawdown_pct"],
        cash_pct=data["meta"]["cash_pct"],
        positions=[PortfolioPosition(**p) for p in data["positions"]],
    )


@dataclass
class ToolCallLog:
    tool: str
    ok: bool
    detail: str = ""
    duration_ms: int = 3


def _load(sample_dir: Path, name: str) -> dict[str, Any]:
    with open(sample_dir / name, encoding="utf-8") as f:
        return json.load(f)


def _materialize(
    item: dict[str, Any],
    as_of: datetime,
    *,
    source_id: str,
    source_tier: SourceTier,  # type: ignore[name-defined]
) -> RawDocument:
    """把样例中的 days_ago 偏移物化为点时时间三元组。

    available_at = 文件可被公开获取的时间（= 披露日）。13F 等滞后披露的
    『滞后』体现在 delay_lag_days 标签上（数据描述的是更早的报告期），
    而不是把 available_at 推后。
    """
    published = as_of - timedelta(days=float(item["days_ago"]))
    return RawDocument(
        doc_id=item["doc_id"],
        source_id=item.get("source_id", source_id),
        source_tier=source_tier,
        url=item["url"],
        title=item["title"],
        content=item["content"],
        published_at=published,
        available_at=published,
        retrieved_at=as_of,
        untrusted=True,
    )


def _approved_or_skip(
    registry: RightsRegistry, source_id: str, log: list[ToolCallLog]
) -> bool:
    try:
        registry.require_approved(source_id)
        return True
    except RightsError as exc:
        log.append(ToolCallLog(tool="rights_gate", ok=False, detail=str(exc)))
        return False


class SecConnector:
    """SEC EDGAR + 公司 IR 只读连接器。"""

    name = "sec_edgar_readonly"

    def __init__(self, registry: RightsRegistry, sample_dir: Path = SAMPLE_DIR):
        self._registry = registry
        self._data = _load(sample_dir, "filings_sample.json")
        self.calls: list[ToolCallLog] = []

    def fetch_filings(self, ticker: str, as_of: datetime) -> list[RawDocument]:
        docs: list[RawDocument] = []
        for item in self._data["documents"]:
            if not _approved_or_skip(self._registry, item["source_id"], self.calls):
                continue
            doc = _materialize(item, as_of, source_id=item["source_id"], source_tier=SourceTier(item["source_tier"]))
            docs.append(doc)
        self.calls.append(
            ToolCallLog(tool=f"{self.name}.fetch_filings", ok=True, detail=f"{len(docs)} docs for {ticker}")
        )
        return docs


class MarketConnector:
    """行情快照 + 技术特征（只读）。stale_hours>0 时返回过期快照（演示失败分支）。"""

    name = "market_readonly"

    def __init__(self, registry: RightsRegistry, sample_dir: Path = SAMPLE_DIR):
        self._registry = registry
        self._data = _load(sample_dir, "market_sample.json")
        self.calls: list[ToolCallLog] = []

    def snapshot(self, ticker: str, as_of: datetime, stale: bool = False) -> MarketSnapshot:
        if not _approved_or_skip(self._registry, MARKET_SOURCE, self.calls):
            raise RightsError("market source not approved")
        if stale:
            hours = self._data["stale_variant"]["as_of_hours_ago"]
            f = self._data["fresh"]
        else:
            hours = self._data["fresh"]["as_of_hours_ago"]
            f = self._data["fresh"]
        snap = MarketSnapshot(
            ticker=ticker,
            last_price=f["last_price"],
            prev_close=f["prev_close"],
            change_pct_1d=f["change_pct_1d"],
            as_of=as_of - timedelta(hours=float(hours)),
            source_id=MARKET_SOURCE,
            features=MarketFeatures(**{k: f[k] for k in MarketFeatures.model_fields}),
        )
        self.calls.append(
            ToolCallLog(tool=f"{self.name}.snapshot", ok=True, detail=f"as_of={snap.as_of.isoformat()}")
        )
        return snap


class NewsConnector:
    """授权新闻 RSS（7 日窗口点时过滤；不绕过付费墙）。"""

    name = "news_rss_readonly"
    window_days = 7

    def __init__(self, registry: RightsRegistry, sample_dir: Path = SAMPLE_DIR):
        self._registry = registry
        self._data = _load(sample_dir, "news_sample.json")
        self.calls: list[ToolCallLog] = []

    def fetch_window(self, ticker: str, as_of: datetime) -> list[RawDocument]:
        window = timedelta(days=self._data["meta"]["window_days"])
        docs: list[RawDocument] = []
        excluded = 0
        for item in self._data["documents"]:
            if not _approved_or_skip(self._registry, item["source_id"], self.calls):
                continue
            doc = _materialize(item, as_of, source_id=item["source_id"], source_tier=SourceTier(item["source_tier"]))
            if as_of - doc.published_at > window:
                excluded += 1
                continue
            docs.append(doc)
        self.calls.append(
            ToolCallLog(
                tool=f"{self.name}.fetch_window",
                ok=True,
                detail=f"{len(docs)} in window, {excluded} filtered out (PIT)",
            )
        )
        return docs


class CreatorConnector:
    """已授权创作者内容（只读）。inject_injection=True 时带入注入帖（演示分支）。"""

    name = "creator_readonly"

    def __init__(self, registry: RightsRegistry, sample_dir: Path = SAMPLE_DIR):
        self._registry = registry
        self._data = _load(sample_dir, "creator_sample.json")
        self.calls: list[ToolCallLog] = []

    def fetch_views(
        self, source_ids: list[str], as_of: datetime, include_injection: bool = False
    ) -> list[RawDocument]:
        docs: list[RawDocument] = []
        for item in self._data["documents"]:
            if item.get("demo_only") and not include_injection:
                continue
            if item["source_id"] not in source_ids:
                continue
            if not _approved_or_skip(self._registry, item["source_id"], self.calls):
                continue
            docs.append(
                _materialize(item, as_of, source_id=item["source_id"], source_tier=SourceTier(item["source_tier"]))
            )
        self.calls.append(
            ToolCallLog(tool=f"{self.name}.fetch_views", ok=True, detail=f"{len(docs)} docs")
        )
        return docs
