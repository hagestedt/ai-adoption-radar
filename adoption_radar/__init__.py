"""AI Adoption Radar — adoption observability for open-source AI/agent tools.

A small, SDK-first data product that tracks public GitHub adoption signals
(stars, forks, open issues, watchers) for a curated basket of well-known
open-source AI / agent developer tools, stores daily snapshots in SQLite, and
exposes them for querying and visualization.

The public surface is intentionally small. In almost all cases you want
:class:`RadarService`:

    >>> from adoption_radar import RadarService
    >>> radar = RadarService.open()
    >>> repos = radar.list_tracked_repos()

The FastAPI service and the MCP server in this repo are thin consumers of this
exact API — no business logic lives outside the SDK.
"""

from __future__ import annotations

from .config import TRACKED_REPOS, Settings, resolve_repo
from .errors import (
    FetchError,
    GitHubHTTPError,
    InvalidArgumentError,
    NetworkError,
    NoDataError,
    RadarError,
    RateLimitError,
    RepoNotFoundError,
    StorageError,
    UnknownRepoError,
)
from .fetch import GitHubClient
from .models import (
    METRICS,
    Comparison,
    LeaderboardEntry,
    Mover,
    Repo,
    Snapshot,
    Trend,
    TrendPoint,
)
from .query import QueryService
from .service import RadarService
from .store import Store

__version__ = "0.1.0"

__all__ = [
    "__version__",
    # Primary entrypoint
    "RadarService",
    # Composed layers (for advanced use / DI)
    "GitHubClient",
    "Store",
    "QueryService",
    # Config
    "Settings",
    "TRACKED_REPOS",
    "resolve_repo",
    # Models
    "METRICS",
    "Repo",
    "Snapshot",
    "Trend",
    "TrendPoint",
    "Mover",
    "LeaderboardEntry",
    "Comparison",
    # Errors
    "RadarError",
    "UnknownRepoError",
    "NoDataError",
    "InvalidArgumentError",
    "FetchError",
    "RateLimitError",
    "RepoNotFoundError",
    "GitHubHTTPError",
    "NetworkError",
    "StorageError",
]
