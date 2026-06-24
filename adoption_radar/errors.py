"""Typed exception hierarchy for the AI Adoption Radar SDK.

Every error raised by the SDK is a subclass of :class:`RadarError` and carries a
stable, machine-readable ``code``. Consumers (the FastAPI layer, the MCP server,
tests) can branch on the exception type or on ``error.code`` without parsing
human-readable messages.

Error codes
-----------
=========================  =========================================  ====================================
Code                       Exception                                  Typical cause
=========================  =========================================  ====================================
``unknown_repo``           :class:`UnknownRepoError`                  A repo not in the tracked basket
``no_data``                :class:`NoDataError`                       No snapshots stored for a repo yet
``rate_limited``           :class:`RateLimitError`                    GitHub API rate limit exhausted
``not_found``              :class:`RepoNotFoundError`                 GitHub returned 404 for the repo
``http_error``             :class:`GitHubHTTPError`                   Other non-2xx GitHub response
``network_error``          :class:`NetworkError`                      DNS/connection/timeout failure
``invalid_argument``       :class:`InvalidArgumentError`              Bad metric, window, or parameter
``storage_error``          :class:`StorageError`                      SQLite read/write failure
=========================  =========================================  ====================================
"""

from __future__ import annotations

from typing import Optional


class RadarError(Exception):
    """Base class for every error raised by the SDK.

    Attributes:
        code: A stable, machine-readable identifier for the error category.
        message: A human-readable description.
    """

    #: Stable machine-readable identifier. Overridden by each subclass.
    code: str = "radar_error"

    def __init__(self, message: str, *, code: Optional[str] = None) -> None:
        super().__init__(message)
        self.message = message
        if code is not None:
            self.code = code

    def __str__(self) -> str:  # pragma: no cover - trivial
        return f"[{self.code}] {self.message}"


# --- Domain / query errors -------------------------------------------------


class UnknownRepoError(RadarError):
    """Raised when a repo slug is not part of the curated tracked basket."""

    code = "unknown_repo"


class NoDataError(RadarError):
    """Raised when a query has no stored snapshots to operate on."""

    code = "no_data"


class InvalidArgumentError(RadarError):
    """Raised when a caller passes an unsupported metric, window, or value."""

    code = "invalid_argument"


# --- Fetch / network errors ------------------------------------------------


class FetchError(RadarError):
    """Base class for failures while talking to the GitHub API."""

    code = "fetch_error"


class RateLimitError(FetchError):
    """Raised when the GitHub API rate limit has been exhausted.

    Attributes:
        reset_at: Unix timestamp (seconds) when the limit resets, if known.
    """

    code = "rate_limited"

    def __init__(self, message: str, *, reset_at: Optional[int] = None) -> None:
        super().__init__(message)
        self.reset_at = reset_at


class RepoNotFoundError(FetchError):
    """Raised when GitHub returns 404 for a repository."""

    code = "not_found"


class GitHubHTTPError(FetchError):
    """Raised for non-2xx GitHub responses that are not 403/404.

    Attributes:
        status_code: The HTTP status code returned by GitHub.
    """

    code = "http_error"

    def __init__(self, message: str, *, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class NetworkError(FetchError):
    """Raised on DNS, connection, or timeout failures reaching GitHub."""

    code = "network_error"


# --- Storage errors --------------------------------------------------------


class StorageError(RadarError):
    """Raised when the SQLite storage layer fails to read or write."""

    code = "storage_error"


__all__ = [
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
