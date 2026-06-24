"""Shared pytest fixtures for the AI Adoption Radar SDK test suite.

All fixtures are in-memory and offline. The GitHub network layer is never
touched here; ``test_fetch.py`` mocks HTTP with ``respx`` where needed, and the
API tests use the committed seed DB via ``RadarService.open()``.
"""

from __future__ import annotations

from typing import Iterator

import pytest

from adoption_radar import RadarService, Store
from adoption_radar.config import TRACKED_REPOS
from adoption_radar.seed import build_snapshots


@pytest.fixture
def store() -> Iterator[Store]:
    """An in-memory store with schema initialized and the basket upserted."""
    store = Store(":memory:")
    store.init_schema()
    store.upsert_repos(TRACKED_REPOS)
    try:
        yield store
    finally:
        store.close()


@pytest.fixture
def seeded_store(store: Store) -> Iterator[Store]:
    """An in-memory store additionally loaded with ~10 days of seed snapshots.

    Uses :func:`adoption_radar.seed.build_snapshots` for realistic, deterministic
    data across all 12 tracked repos. Dates are relative to "now", so the default
    30-day query windows in the SDK cover them.
    """
    store.upsert_snapshots(build_snapshots(days=10))
    yield store


@pytest.fixture
def service(seeded_store: Store) -> Iterator[RadarService]:
    """A RadarService wrapping the seeded in-memory store (offline, no client).

    Built via ``__init__`` (not ``.open()``) so it stays in-memory and never
    instantiates a GitHub client.
    """
    svc = RadarService(store=seeded_store)
    try:
        yield svc
    finally:
        svc.close()
