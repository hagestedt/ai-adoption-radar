"""Tests for the SQLite storage layer (:class:`adoption_radar.store.Store`)."""

from __future__ import annotations

from adoption_radar import Store
from adoption_radar.config import TRACKED_REPOS
from adoption_radar.models import Snapshot


def _snap(slug: str, captured_at: str, stars: int) -> Snapshot:
    """Build a Snapshot with the given star value (other metrics are filler)."""
    return Snapshot(
        repo_slug=slug,
        captured_at=captured_at,
        stars=stars,
        forks=stars // 10,
        open_issues=5,
        watchers=stars // 100,
    )


def test_schema_init_and_repo_upsert_idempotent(store: Store) -> None:
    # The `store` fixture already upserted TRACKED_REPOS once.
    assert len(store.get_repos()) == 12

    # Upserting the same basket again must not duplicate rows.
    store.upsert_repos(TRACKED_REPOS)
    repos = store.get_repos()
    assert len(repos) == 12


def test_snapshot_upsert_idempotent_latest_wins(store: Store) -> None:
    slug = TRACKED_REPOS[0].slug
    ts = "2026-06-01T12:00:00+00:00"

    store.upsert_snapshot(_snap(slug, ts, stars=100))
    store.upsert_snapshot(_snap(slug, ts, stars=250))

    # Same (repo_slug, captured_at) -> single row, latest value wins.
    assert store.snapshot_count() == 1
    rows = store.get_snapshots(slug)
    assert len(rows) == 1
    assert rows[0].stars == 250


def test_get_snapshots_since_filter_and_ordering(store: Store) -> None:
    slug = TRACKED_REPOS[0].slug
    store.upsert_snapshots(
        [
            _snap(slug, "2026-06-01T12:00:00+00:00", 100),
            _snap(slug, "2026-06-03T12:00:00+00:00", 120),
            _snap(slug, "2026-06-05T12:00:00+00:00", 140),
        ]
    )

    result = store.get_snapshots(slug, since="2026-06-03T12:00:00+00:00")
    captured = [s.captured_at for s in result]

    # Only rows >= since, ascending.
    assert captured == [
        "2026-06-03T12:00:00+00:00",
        "2026-06-05T12:00:00+00:00",
    ]
    assert [s.stars for s in result] == [120, 140]


def test_latest_snapshot_returns_newest(store: Store) -> None:
    slug = TRACKED_REPOS[0].slug
    assert store.latest_snapshot(slug) is None

    store.upsert_snapshots(
        [
            _snap(slug, "2026-06-01T12:00:00+00:00", 100),
            _snap(slug, "2026-06-05T12:00:00+00:00", 140),
            _snap(slug, "2026-06-03T12:00:00+00:00", 120),
        ]
    )

    latest = store.latest_snapshot(slug)
    assert latest is not None
    assert latest.captured_at == "2026-06-05T12:00:00+00:00"
    assert latest.stars == 140


def test_snapshot_count(store: Store) -> None:
    assert store.snapshot_count() == 0

    slug_a = TRACKED_REPOS[0].slug
    slug_b = TRACKED_REPOS[1].slug
    store.upsert_snapshots(
        [
            _snap(slug_a, "2026-06-01T12:00:00+00:00", 100),
            _snap(slug_a, "2026-06-02T12:00:00+00:00", 110),
            _snap(slug_b, "2026-06-01T12:00:00+00:00", 200),
        ]
    )

    assert store.snapshot_count() == 3
