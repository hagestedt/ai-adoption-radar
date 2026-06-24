"""Read / analytics layer.

Pure query logic over the :class:`~adoption_radar.store.Store`. This is the
business logic the API and MCP server consume; neither of those layers
re-implements any of it. Every method validates its inputs against the curated
basket and raises typed errors on bad arguments or missing data.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import List, Optional

from .config import resolve_repo
from .errors import InvalidArgumentError, NoDataError, UnknownRepoError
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
from .store import Store


def _validate_metric(metric: str) -> str:
    if metric not in METRICS:
        raise InvalidArgumentError(
            f"Unknown metric {metric!r}. Valid metrics: {', '.join(METRICS)}."
        )
    return metric


def _validate_days(days: int) -> int:
    if days <= 0:
        raise InvalidArgumentError(f"`days` must be a positive integer, got {days}.")
    return days


def _since_iso(days: int) -> str:
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    return cutoff.replace(microsecond=0).isoformat()


class QueryService:
    """Analytical read methods over stored snapshots.

    Args:
        store: An initialized :class:`~adoption_radar.store.Store`.
    """

    def __init__(self, store: Store) -> None:
        self._store = store

    # --- repo resolution --------------------------------------------------

    def resolve(self, identifier: str) -> Repo:
        """Resolve an identifier to a tracked :class:`Repo` or raise.

        Args:
            identifier: A slug, bare name, or display name.

        Returns:
            The matching repo.

        Raises:
            UnknownRepoError: If the identifier is not in the tracked basket.
        """
        repo = resolve_repo(identifier)
        if repo is None:
            raise UnknownRepoError(
                f"{identifier!r} is not a tracked repository. "
                "Call list_tracked_repos() to see the basket."
            )
        return repo

    def list_tracked_repos(self) -> List[Repo]:
        """Return the curated basket of tracked repos (from storage)."""
        return self._store.get_repos()

    # --- trend ------------------------------------------------------------

    def get_trend(
        self, identifier: str, *, since_days: int = 30, metric: str = "stars"
    ) -> Trend:
        """Return a metric time series for one repo.

        Args:
            identifier: Slug, name, or display name of the repo.
            since_days: How many days back to include (default 30).
            metric: Which metric to plot (default ``"stars"``).

        Returns:
            A :class:`~adoption_radar.models.Trend`.

        Raises:
            UnknownRepoError: Unknown repo.
            InvalidArgumentError: Bad metric or non-positive ``since_days``.
            NoDataError: No snapshots stored for the repo in the window.
        """
        repo = self.resolve(identifier)
        _validate_metric(metric)
        _validate_days(since_days)

        snapshots = self._store.get_snapshots(repo.slug, since=_since_iso(since_days))
        if not snapshots:
            raise NoDataError(
                f"No snapshots for {repo.slug} in the last {since_days} days. "
                "Run a refresh or load the seed data."
            )
        points = [TrendPoint(s.captured_at, s.metric(metric)) for s in snapshots]
        return Trend(repo=repo, metric=metric, points=points)

    # --- leaderboard ------------------------------------------------------

    def leaderboard(
        self, *, metric: str = "stars", limit: Optional[int] = None
    ) -> List[LeaderboardEntry]:
        """Rank tracked repos by the latest value of ``metric``, descending.

        Repos with no stored snapshots are omitted.

        Args:
            metric: Which metric to rank by (default ``"stars"``).
            limit: Optional cap on the number of rows returned.

        Returns:
            Ranked leaderboard entries (rank starts at 1).

        Raises:
            InvalidArgumentError: Bad metric or non-positive ``limit``.
        """
        _validate_metric(metric)
        if limit is not None and limit <= 0:
            raise InvalidArgumentError(f"`limit` must be positive, got {limit}.")

        scored: List[tuple[Repo, int]] = []
        for repo in self._store.get_repos():
            latest = self._store.latest_snapshot(repo.slug)
            if latest is not None:
                scored.append((repo, latest.metric(metric)))

        scored.sort(key=lambda pair: pair[1], reverse=True)
        if limit is not None:
            scored = scored[:limit]

        return [
            LeaderboardEntry(rank=i + 1, repo=repo, metric=metric, value=value)
            for i, (repo, value) in enumerate(scored)
        ]

    # --- top movers -------------------------------------------------------

    def top_movers(
        self,
        *,
        metric: str = "stars",
        window_days: int = 7,
        limit: int = 5,
        by: str = "absolute",
    ) -> List[Mover]:
        """Return repos with the largest change in ``metric`` over a window.

        Compares each repo's latest value to its value at (or just before) the
        start of the window. Repos without coverage on both ends are skipped.

        Args:
            metric: Which metric to measure (default ``"stars"``).
            window_days: Length of the look-back window in days (default 7).
            limit: Max number of movers to return (default 5).
            by: Sort key — ``"absolute"`` (raw change) or ``"percent"``.

        Returns:
            Movers sorted by the chosen change measure, descending.

        Raises:
            InvalidArgumentError: Bad metric, window, limit, or ``by``.
        """
        _validate_metric(metric)
        _validate_days(window_days)
        if limit <= 0:
            raise InvalidArgumentError(f"`limit` must be positive, got {limit}.")
        if by not in ("absolute", "percent"):
            raise InvalidArgumentError(
                f"`by` must be 'absolute' or 'percent', got {by!r}."
            )

        window_start = _since_iso(window_days)
        movers: List[Mover] = []

        for repo in self._store.get_repos():
            all_snaps = self._store.get_snapshots(repo.slug)
            if len(all_snaps) < 2:
                continue
            start_snap = self._baseline_snapshot(all_snaps, window_start)
            end_snap = all_snaps[-1]
            if start_snap is None or start_snap.captured_at == end_snap.captured_at:
                continue

            start_val = start_snap.metric(metric)
            end_val = end_snap.metric(metric)
            abs_change = end_val - start_val
            pct_change = (abs_change / start_val * 100.0) if start_val else 0.0
            movers.append(
                Mover(
                    repo=repo,
                    metric=metric,
                    start_value=start_val,
                    end_value=end_val,
                    absolute_change=abs_change,
                    percent_change=pct_change,
                )
            )

        key = (
            (lambda m: m.absolute_change)
            if by == "absolute"
            else (lambda m: m.percent_change)
        )
        movers.sort(key=key, reverse=True)
        return movers[:limit]

    @staticmethod
    def _baseline_snapshot(
        snapshots: List[Snapshot], window_start_iso: str
    ) -> Optional[Snapshot]:
        """Pick the baseline snapshot for a window.

        Prefer the latest snapshot at or before ``window_start`` (so the delta
        reflects the full window). If none predates the window, fall back to the
        earliest available snapshot.
        """
        baseline: Optional[Snapshot] = None
        for snap in snapshots:  # chronological
            if snap.captured_at <= window_start_iso:
                baseline = snap
            else:
                break
        return baseline if baseline is not None else snapshots[0]

    # --- comparison -------------------------------------------------------

    def compare(
        self,
        identifier_a: str,
        identifier_b: str,
        *,
        since_days: int = 30,
        metric: str = "stars",
    ) -> Comparison:
        """Compare two repos' trends on one metric over a window.

        Args:
            identifier_a: First repo (slug/name/display name).
            identifier_b: Second repo.
            since_days: Look-back window in days (default 30).
            metric: Which metric to compare (default ``"stars"``).

        Returns:
            A :class:`~adoption_radar.models.Comparison`.

        Raises:
            UnknownRepoError: Either repo is unknown.
            InvalidArgumentError: Bad metric or window.
            NoDataError: Either repo has no data in the window.
        """
        trend_a = self.get_trend(identifier_a, since_days=since_days, metric=metric)
        trend_b = self.get_trend(identifier_b, since_days=since_days, metric=metric)
        return Comparison(metric=metric, repo_a=trend_a, repo_b=trend_b)


__all__ = ["QueryService"]
