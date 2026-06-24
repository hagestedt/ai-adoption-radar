"""GitHub REST API client.

Pulls public repository metrics. Works **unauthenticated** for low volume; if a
``GITHUB_TOKEN`` is provided via :class:`~adoption_radar.config.Settings`, it is
sent as a bearer token to raise the rate limit from 60 to 5000 requests/hour.

All failures are surfaced as typed :mod:`~adoption_radar.errors` exceptions:

* 403 with an exhausted rate limit -> :class:`RateLimitError`
* 404 -> :class:`RepoNotFoundError`
* other non-2xx -> :class:`GitHubHTTPError`
* DNS/connection/timeout -> :class:`NetworkError`
"""

from __future__ import annotations

from typing import Dict, Optional

import httpx

from .config import GITHUB_API_BASE, Settings
from .errors import (
    GitHubHTTPError,
    NetworkError,
    RateLimitError,
    RepoNotFoundError,
)
from .models import Repo, Snapshot, utcnow_iso


class GitHubClient:
    """A thin, typed client over the GitHub REST repos endpoint.

    Args:
        settings: SDK settings (provides the optional token, timeout, UA).
        client: Optional pre-built :class:`httpx.Client`, primarily for tests
            and connection reuse. If omitted, one is created lazily and owned
            by this instance.
    """

    def __init__(
        self,
        settings: Optional[Settings] = None,
        *,
        client: Optional[httpx.Client] = None,
    ) -> None:
        self.settings = settings or Settings.from_env()
        self._owns_client = client is None
        self._client = client or httpx.Client(
            base_url=GITHUB_API_BASE,
            timeout=self.settings.request_timeout,
            headers=self._default_headers(),
        )

    def _default_headers(self) -> Dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
            "User-Agent": self.settings.user_agent,
        }
        if self.settings.github_token:
            headers["Authorization"] = f"Bearer {self.settings.github_token}"
        return headers

    # --- public API -------------------------------------------------------

    def fetch_snapshot(self, repo: Repo) -> Snapshot:
        """Fetch a fresh metric snapshot for ``repo`` from the GitHub API.

        Args:
            repo: The repository to fetch.

        Returns:
            A :class:`~adoption_radar.models.Snapshot` stamped with the current
            UTC time.

        Raises:
            RateLimitError: The API rate limit is exhausted.
            RepoNotFoundError: GitHub returned 404 for the repo.
            GitHubHTTPError: Any other non-2xx response.
            NetworkError: DNS, connection, or timeout failure.
        """
        payload = self._get_repo_json(repo.slug)
        return Snapshot(
            repo_slug=repo.slug,
            captured_at=utcnow_iso(),
            stars=int(payload.get("stargazers_count", 0)),
            forks=int(payload.get("forks_count", 0)),
            open_issues=int(payload.get("open_issues_count", 0)),
            watchers=int(payload.get("subscribers_count", payload.get("watchers_count", 0))),
        )

    # --- internals --------------------------------------------------------

    def _get_repo_json(self, slug: str) -> Dict[str, object]:
        try:
            resp = self._client.get(f"/repos/{slug}", headers=self._default_headers())
        except httpx.TimeoutException as exc:
            raise NetworkError(f"Timed out fetching {slug}: {exc}") from exc
        except httpx.TransportError as exc:
            raise NetworkError(f"Network error fetching {slug}: {exc}") from exc

        if resp.status_code == 200:
            return resp.json()

        if resp.status_code == 404:
            raise RepoNotFoundError(f"Repository not found: {slug}")

        if resp.status_code in (403, 429) and self._is_rate_limited(resp):
            reset = resp.headers.get("X-RateLimit-Reset")
            raise RateLimitError(
                "GitHub API rate limit exceeded. Set GITHUB_TOKEN to raise the "
                "limit, or run against the seed data.",
                reset_at=int(reset) if reset and reset.isdigit() else None,
            )

        raise GitHubHTTPError(
            f"GitHub returned {resp.status_code} for {slug}: {resp.text[:200]}",
            status_code=resp.status_code,
        )

    @staticmethod
    def _is_rate_limited(resp: httpx.Response) -> bool:
        """Heuristic: a 403/429 with remaining==0 is a rate-limit response."""
        remaining = resp.headers.get("X-RateLimit-Remaining")
        if remaining is not None and remaining.isdigit():
            return int(remaining) == 0
        # Fall back to body sniffing when headers are absent.
        return "rate limit" in resp.text.lower()

    # --- lifecycle --------------------------------------------------------

    def close(self) -> None:
        """Close the underlying HTTP client if this instance owns it."""
        if self._owns_client:
            self._client.close()

    def __enter__(self) -> "GitHubClient":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()


__all__ = ["GitHubClient"]
