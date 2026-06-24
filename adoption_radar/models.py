"""Typed data models for the AI Adoption Radar SDK.

All models are plain :mod:`dataclasses` with type hints. They are JSON-friendly
via :meth:`to_dict`, which is what the FastAPI layer and MCP server serialize.
Keeping these as dataclasses (rather than pydantic) keeps the core SDK
dependency-light; the API layer adds pydantic/FastAPI on top as a consumer.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

#: Metrics that can be tracked, trended, ranked, and compared.
METRICS = ("stars", "forks", "open_issues", "watchers")


def utcnow_iso() -> str:
    """Return the current UTC time as an ISO-8601 string (second precision)."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


@dataclass(frozen=True)
class Repo:
    """A tracked repository in the curated basket.

    Attributes:
        slug: The ``owner/name`` identifier, e.g. ``"langchain-ai/langchain"``.
        display_name: A short human label, e.g. ``"LangChain"``.
        category: A coarse grouping, e.g. ``"framework"`` or ``"inference"``.
        description: One-line description of what the tool does.
        homepage: Optional project homepage URL.
    """

    slug: str
    display_name: str
    category: str
    description: str = ""
    homepage: Optional[str] = None

    @property
    def owner(self) -> str:
        """The owner/org portion of the slug."""
        return self.slug.split("/", 1)[0]

    @property
    def name(self) -> str:
        """The repository-name portion of the slug."""
        return self.slug.split("/", 1)[1]

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a plain JSON-friendly dict."""
        return asdict(self)


@dataclass(frozen=True)
class Snapshot:
    """A point-in-time capture of a repository's public metrics.

    Attributes:
        repo_slug: The ``owner/name`` slug this snapshot belongs to.
        captured_at: ISO-8601 UTC timestamp when the metrics were captured.
        stars: Stargazer count.
        forks: Fork count.
        open_issues: Open issues + open PRs (GitHub conflates these).
        watchers: Subscriber/watcher count.
    """

    repo_slug: str
    captured_at: str
    stars: int
    forks: int
    open_issues: int
    watchers: int

    def metric(self, name: str) -> int:
        """Return the value of ``name`` (one of :data:`METRICS`)."""
        return int(getattr(self, name))

    def to_dict(self) -> Dict[str, Any]:
        """Serialize to a plain JSON-friendly dict."""
        return asdict(self)


@dataclass(frozen=True)
class TrendPoint:
    """A single (date, value) sample in a metric time series.

    Attributes:
        captured_at: ISO-8601 UTC timestamp of the sample.
        value: The metric value at that time.
    """

    captured_at: str
    value: int

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True)
class Trend:
    """A metric time series for one repository over a window.

    Attributes:
        repo: The repository the trend is for.
        metric: Which metric is plotted (one of :data:`METRICS`).
        points: Chronologically ordered samples.
    """

    repo: Repo
    metric: str
    points: List[TrendPoint] = field(default_factory=list)

    @property
    def latest(self) -> Optional[int]:
        """The most recent value, or ``None`` if the series is empty."""
        return self.points[-1].value if self.points else None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo": self.repo.to_dict(),
            "metric": self.metric,
            "points": [p.to_dict() for p in self.points],
            "latest": self.latest,
        }


@dataclass(frozen=True)
class Mover:
    """A repository's change in a metric over a window (for "top movers").

    Attributes:
        repo: The repository.
        metric: Which metric moved.
        start_value: Value at the start of the window.
        end_value: Value at the end of the window.
        absolute_change: ``end_value - start_value``.
        percent_change: Percentage change relative to ``start_value`` (0 if
            ``start_value`` is 0).
    """

    repo: Repo
    metric: str
    start_value: int
    end_value: int
    absolute_change: int
    percent_change: float

    def to_dict(self) -> Dict[str, Any]:
        return {
            "repo": self.repo.to_dict(),
            "metric": self.metric,
            "start_value": self.start_value,
            "end_value": self.end_value,
            "absolute_change": self.absolute_change,
            "percent_change": round(self.percent_change, 2),
        }


@dataclass(frozen=True)
class LeaderboardEntry:
    """One row in a leaderboard ranked by a metric.

    Attributes:
        rank: 1-based position.
        repo: The repository.
        metric: Which metric the leaderboard ranks by.
        value: The current value of that metric.
    """

    rank: int
    repo: Repo
    metric: str
    value: int

    def to_dict(self) -> Dict[str, Any]:
        return {
            "rank": self.rank,
            "repo": self.repo.to_dict(),
            "metric": self.metric,
            "value": self.value,
        }


@dataclass(frozen=True)
class Comparison:
    """A side-by-side comparison of two repositories on one metric.

    Attributes:
        metric: Which metric is compared.
        repo_a: First repository's trend.
        repo_b: Second repository's trend.
    """

    metric: str
    repo_a: Trend
    repo_b: Trend

    def to_dict(self) -> Dict[str, Any]:
        return {
            "metric": self.metric,
            "repo_a": self.repo_a.to_dict(),
            "repo_b": self.repo_b.to_dict(),
        }


__all__ = [
    "METRICS",
    "utcnow_iso",
    "Repo",
    "Snapshot",
    "TrendPoint",
    "Trend",
    "Mover",
    "LeaderboardEntry",
    "Comparison",
]
