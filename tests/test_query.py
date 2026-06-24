"""Tests for the analytics / read layer (:class:`QueryService` via service).

The ``service`` fixture wraps a seeded in-memory store, so these run fully
offline. Error-case tests build their own minimal stores where needed.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import pytest

from adoption_radar import (
    InvalidArgumentError,
    NoDataError,
    QueryService,
    RadarService,
    Store,
    UnknownRepoError,
)
from adoption_radar.config import TRACKED_REPOS
from adoption_radar.models import Snapshot


def _snap(slug: str, captured_at: str, stars: int) -> Snapshot:
    return Snapshot(
        repo_slug=slug,
        captured_at=captured_at,
        stars=stars,
        forks=stars // 10,
        open_issues=5,
        watchers=stars // 100,
    )


# --- happy paths -----------------------------------------------------------


def test_list_tracked_repos(service: RadarService) -> None:
    assert len(service.list_tracked_repos()) == 12


def test_get_trend_ordered_and_latest(service: RadarService) -> None:
    trend = service.get_trend("ollama", since_days=30, metric="stars")

    assert trend.metric == "stars"
    assert trend.repo.slug == "ollama/ollama"
    assert len(trend.points) > 0

    timestamps = [p.captured_at for p in trend.points]
    assert timestamps == sorted(timestamps)  # chronological
    assert trend.latest == trend.points[-1].value


def test_leaderboard_sorted_desc_ranks_and_limit(service: RadarService) -> None:
    board = service.leaderboard(metric="stars", limit=3)

    assert len(board) == 3
    # Ranks start at 1 and increment.
    assert [e.rank for e in board] == [1, 2, 3]
    # Descending by value.
    values = [e.value for e in board]
    assert values == sorted(values, reverse=True)


def test_top_movers_absolute_ordering(service: RadarService) -> None:
    movers = service.top_movers(metric="stars", window_days=7, limit=5)

    assert len(movers) > 0
    changes = [m.absolute_change for m in movers]
    assert changes == sorted(changes, reverse=True)
    # absolute_change is exactly end - start for every mover.
    for m in movers:
        assert m.absolute_change == m.end_value - m.start_value


def test_top_movers_by_percent_changes_ordering(store: Store) -> None:
    """A small hand-built store where absolute and percent orderings differ.

    repo A: 1000 -> 1100  (abs +100, pct +10%)
    repo B:  100 ->  150  (abs  +50, pct +50%)

    By absolute, A leads; by percent, B leads.

    Dates are relative to "now": the baseline sits before the 7-day window and
    the latest sits inside it, so ``top_movers`` computes a real delta (its
    baseline picker requires a snapshot at/before the window start that differs
    from the latest snapshot).
    """
    now = datetime.now(timezone.utc).replace(microsecond=0)
    before_window = (now - timedelta(days=20)).isoformat()
    recent = (now - timedelta(days=1)).isoformat()

    a = TRACKED_REPOS[0].slug
    b = TRACKED_REPOS[1].slug
    store.upsert_snapshots(
        [
            _snap(a, before_window, 1000),
            _snap(a, recent, 1100),
            _snap(b, before_window, 100),
            _snap(b, recent, 150),
        ]
    )
    query = QueryService(store)

    by_abs = query.top_movers(metric="stars", window_days=7, limit=5, by="absolute")
    by_pct = query.top_movers(metric="stars", window_days=7, limit=5, by="percent")

    assert [m.repo.slug for m in by_abs][0] == a
    assert [m.repo.slug for m in by_pct][0] == b
    # Both surface the same two repos, just ordered differently.
    assert {m.repo.slug for m in by_abs} == {a, b}
    assert {m.repo.slug for m in by_pct} == {a, b}


# --- error cases -----------------------------------------------------------


def test_get_trend_unknown_repo_raises(service: RadarService) -> None:
    with pytest.raises(UnknownRepoError) as exc_info:
        service.get_trend("nonexistent-repo")
    assert exc_info.value.code == "unknown_repo"


def test_get_trend_bad_metric_raises(service: RadarService) -> None:
    with pytest.raises(InvalidArgumentError) as exc_info:
        service.get_trend("ollama", metric="bogus")
    assert exc_info.value.code == "invalid_argument"


def test_get_trend_nonpositive_since_days_raises(service: RadarService) -> None:
    with pytest.raises(InvalidArgumentError) as exc_info:
        service.get_trend("ollama", since_days=0)
    assert exc_info.value.code == "invalid_argument"


def test_get_trend_no_data_raises(store: Store) -> None:
    """A valid tracked repo with no stored snapshots -> NoDataError."""
    query = QueryService(store)  # `store` has repos but no snapshots
    with pytest.raises(NoDataError) as exc_info:
        query.get_trend("ollama", since_days=30, metric="stars")
    assert exc_info.value.code == "no_data"


def test_compare_unknown_repo_raises(service: RadarService) -> None:
    with pytest.raises(UnknownRepoError) as exc_info:
        service.compare("ollama", "nonexistent-repo")
    assert exc_info.value.code == "unknown_repo"
