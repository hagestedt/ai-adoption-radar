"""Tests for the FastAPI layer (``api.app:app``).

The app opens a ``RadarService`` against the committed seed DB (``data/sample.db``)
on every request, so these tests run offline against real seeded data.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from api.app import app


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


def test_health(client: TestClient) -> None:
    resp = client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert body["tracked_repos"] == 12


def test_list_repos(client: TestClient) -> None:
    resp = client.get("/api/repos")
    assert resp.status_code == 200
    body = resp.json()
    assert isinstance(body, list)
    assert len(body) == 12


def test_leaderboard_sorted_desc_with_ranks(client: TestClient) -> None:
    resp = client.get("/api/leaderboard", params={"metric": "stars", "limit": 3})
    assert resp.status_code == 200
    board = resp.json()

    assert len(board) == 3
    assert [e["rank"] for e in board] == [1, 2, 3]
    values = [e["value"] for e in board]
    assert values == sorted(values, reverse=True)


def test_top_movers_returns_list(client: TestClient) -> None:
    resp = client.get("/api/top-movers", params={"metric": "stars", "window": 7})
    assert resp.status_code == 200
    assert isinstance(resp.json(), list)


def test_trend_has_points(client: TestClient) -> None:
    resp = client.get("/api/trend/ollama", params={"metric": "stars", "days": 30})
    assert resp.status_code == 200
    body = resp.json()
    assert body["points"]  # non-empty


def test_trend_unknown_repo_404(client: TestClient) -> None:
    resp = client.get("/api/trend/totally-unknown-repo")
    assert resp.status_code == 404
    assert resp.json()["error"]["code"] == "unknown_repo"


def test_leaderboard_bad_metric_400(client: TestClient) -> None:
    resp = client.get("/api/leaderboard", params={"metric": "bogus"})
    assert resp.status_code == 400
    assert resp.json()["error"]["code"] == "invalid_argument"
