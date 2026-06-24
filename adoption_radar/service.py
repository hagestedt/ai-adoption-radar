"""The :class:`RadarService` facade — the single public entrypoint to the SDK.

Consumers (the FastAPI app, the MCP server, the CLI) instantiate this and call
its methods. It composes the three layers:

* :class:`~adoption_radar.fetch.GitHubClient` — pull live metrics (write path).
* :class:`~adoption_radar.store.Store` — persistence.
* :class:`~adoption_radar.query.QueryService` — analytics (read path).

The read methods (``list_tracked_repos``, ``get_trend``, ``leaderboard``,
``top_movers``, ``compare``) are pure delegations to the query layer, so callers
never touch :class:`Store` or :class:`QueryService` directly.

Example:
    >>> from adoption_radar import RadarService
    >>> radar = RadarService.open()                  # uses the seed DB
    >>> board = radar.leaderboard(metric="stars", limit=3)
    >>> [(e.rank, e.repo.display_name, e.value) for e in board]  # doctest: +SKIP
    [(1, 'Transformers', 134000), (2, 'Ollama', 99000), (3, 'LangChain', 95000)]
"""

from __future__ import annotations

from pathlib import Path
from typing import List, Optional

from .config import TRACKED_REPOS, Settings
from .fetch import GitHubClient
from .models import Comparison, LeaderboardEntry, Mover, Repo, Snapshot, Trend
from .query import QueryService
from .store import Store


class RadarService:
    """Facade composing fetch, store, and query into one public API.

    Prefer the :meth:`open` constructor for normal use. The ``__init__`` is
    available for dependency injection in tests (e.g. an in-memory store and a
    mocked client).

    Args:
        store: An initialized store.
        settings: SDK settings.
        client: Optional GitHub client (created lazily if omitted).
    """

    def __init__(
        self,
        store: Store,
        settings: Optional[Settings] = None,
        *,
        client: Optional[GitHubClient] = None,
    ) -> None:
        self.settings = settings or Settings.from_env()
        self._store = store
        self._query = QueryService(store)
        self._client = client
        self._owns_client = client is None

    @classmethod
    def open(cls, db_path: Optional[Path] = None) -> "RadarService":
        """Open a service backed by an on-disk SQLite DB.

        Initializes the schema and seeds repo metadata from the curated basket.
        Snapshot data is **not** fetched here — use :meth:`refresh` for live
        data or load the committed seed DB.

        Args:
            db_path: Optional DB path override (defaults to ``Settings`` /
                the committed ``data/sample.db``).

        Returns:
            A ready-to-use :class:`RadarService`.
        """
        settings = Settings.from_env(db_path=db_path)
        store = Store(settings.db_path)
        store.init_schema()
        store.upsert_repos(TRACKED_REPOS)
        return cls(store=store, settings=settings)

    # --- write path (live fetch) -----------------------------------------

    @property
    def client(self) -> GitHubClient:
        """The lazily-created GitHub client."""
        if self._client is None:
            self._client = GitHubClient(self.settings)
        return self._client

    def refresh_repo(self, identifier: str) -> Snapshot:
        """Fetch and persist a fresh snapshot for one repo.

        Args:
            identifier: Slug, name, or display name of the repo.

        Returns:
            The snapshot that was captured and stored.

        Raises:
            UnknownRepoError: Unknown repo.
            FetchError: Any fetch failure (rate limit, 404, network, HTTP).
        """
        repo = self._query.resolve(identifier)
        snapshot = self.client.fetch_snapshot(repo)
        self._store.upsert_snapshot(snapshot)
        return snapshot

    def refresh_all(self) -> List[Snapshot]:
        """Fetch and persist fresh snapshots for the entire basket.

        Returns:
            The list of captured snapshots.

        Raises:
            FetchError: Propagated from the first failing fetch (e.g. a rate
                limit), so partial progress before the failure is still stored.
        """
        captured: List[Snapshot] = []
        for repo in self.list_tracked_repos():
            snapshot = self.client.fetch_snapshot(repo)
            self._store.upsert_snapshot(snapshot)
            captured.append(snapshot)
        return captured

    # --- read path (delegated to QueryService) ---------------------------

    def list_tracked_repos(self) -> List[Repo]:
        """Return the curated basket of tracked repos."""
        return self._query.list_tracked_repos()

    def get_trend(
        self, identifier: str, *, since_days: int = 30, metric: str = "stars"
    ) -> Trend:
        """Return a metric time series for one repo. See :meth:`QueryService.get_trend`."""
        return self._query.get_trend(
            identifier, since_days=since_days, metric=metric
        )

    def leaderboard(
        self, *, metric: str = "stars", limit: Optional[int] = None
    ) -> List[LeaderboardEntry]:
        """Rank tracked repos by a metric. See :meth:`QueryService.leaderboard`."""
        return self._query.leaderboard(metric=metric, limit=limit)

    def top_movers(
        self,
        *,
        metric: str = "stars",
        window_days: int = 7,
        limit: int = 5,
        by: str = "absolute",
    ) -> List[Mover]:
        """Return the biggest movers over a window. See :meth:`QueryService.top_movers`."""
        return self._query.top_movers(
            metric=metric, window_days=window_days, limit=limit, by=by
        )

    def compare(
        self,
        identifier_a: str,
        identifier_b: str,
        *,
        since_days: int = 30,
        metric: str = "stars",
    ) -> Comparison:
        """Compare two repos on one metric. See :meth:`QueryService.compare`."""
        return self._query.compare(
            identifier_a, identifier_b, since_days=since_days, metric=metric
        )

    # --- lifecycle --------------------------------------------------------

    def close(self) -> None:
        """Release resources (HTTP client and any shared DB connection)."""
        if self._client is not None and self._owns_client:
            self._client.close()
        self._store.close()

    def __enter__(self) -> "RadarService":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


__all__ = ["RadarService"]
