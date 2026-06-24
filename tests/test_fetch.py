"""Tests for the GitHub client (:class:`adoption_radar.fetch.GitHubClient`).

HTTP is mocked with ``respx``; no real network calls are made.

We mount a ``respx.Router`` as an :class:`httpx.MockTransport` on the
``httpx.Client`` that we inject into :class:`GitHubClient`. This scoped approach
(rather than the global ``@respx.mock`` patch) is robust across the httpx 0.28 /
respx 0.21 boundary and exercises the SDK's documented client-injection seam.
respx routes by full URL: ``https://api.github.com/repos/<slug>``.
"""

from __future__ import annotations

import httpx
import pytest
import respx

from adoption_radar import (
    GitHubClient,
    GitHubHTTPError,
    RateLimitError,
    RepoNotFoundError,
    Settings,
)
from adoption_radar.config import GITHUB_API_BASE, TRACKED_REPOS

REPO = TRACKED_REPOS[0]
URL = f"{GITHUB_API_BASE}/repos/{REPO.slug}"


def _client_with_router(router: respx.Router) -> GitHubClient:
    """A GitHubClient whose injected httpx.Client routes through ``router``."""
    http_client = httpx.Client(
        base_url=GITHUB_API_BASE,
        transport=httpx.MockTransport(router.handler),
    )
    return GitHubClient(Settings(), client=http_client)


def test_fetch_snapshot_happy_path() -> None:
    router = respx.Router(assert_all_mocked=True)
    router.get(URL).mock(
        return_value=httpx.Response(
            200,
            json={
                "stargazers_count": 123,
                "forks_count": 45,
                "open_issues_count": 6,
                "subscribers_count": 7,
            },
        )
    )

    client = _client_with_router(router)
    try:
        snap = client.fetch_snapshot(REPO)
    finally:
        client.close()

    assert snap.repo_slug == REPO.slug
    assert snap.stars == 123
    assert snap.forks == 45
    assert snap.open_issues == 6
    assert snap.watchers == 7  # from subscribers_count
    assert snap.captured_at  # stamped with current UTC time


def test_fetch_snapshot_404_raises_repo_not_found() -> None:
    router = respx.Router(assert_all_mocked=True)
    router.get(URL).mock(
        return_value=httpx.Response(404, json={"message": "Not Found"})
    )

    client = _client_with_router(router)
    try:
        with pytest.raises(RepoNotFoundError) as exc_info:
            client.fetch_snapshot(REPO)
    finally:
        client.close()
    assert exc_info.value.code == "not_found"


def test_fetch_snapshot_403_rate_limited_raises() -> None:
    router = respx.Router(assert_all_mocked=True)
    router.get(URL).mock(
        return_value=httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0"},
            json={"message": "API rate limit exceeded"},
        )
    )

    client = _client_with_router(router)
    try:
        with pytest.raises(RateLimitError) as exc_info:
            client.fetch_snapshot(REPO)
    finally:
        client.close()
    assert exc_info.value.code == "rate_limited"


def test_fetch_snapshot_500_raises_http_error() -> None:
    router = respx.Router(assert_all_mocked=True)
    router.get(URL).mock(return_value=httpx.Response(500, text="boom"))

    client = _client_with_router(router)
    try:
        with pytest.raises(GitHubHTTPError) as exc_info:
            client.fetch_snapshot(REPO)
    finally:
        client.close()
    assert exc_info.value.code == "http_error"
    assert exc_info.value.status_code == 500
