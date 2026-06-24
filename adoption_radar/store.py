"""SQLite storage layer.

Owns the schema and all persistence. Two tables:

* ``repos`` — the tracked basket metadata (one row per repo).
* ``snapshots`` — one row per (repo, capture time) with the metric values.

Writes are **idempotent**: re-capturing the same ``(repo_slug, captured_at)``
upserts rather than duplicating. The store is intentionally synchronous and
connection-per-call so it is trivially safe to use from sync code, tests, and
the FastAPI thread pool.
"""

from __future__ import annotations

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterable, Iterator, List, Optional

from .errors import StorageError
from .models import Repo, Snapshot

_SCHEMA = """
CREATE TABLE IF NOT EXISTS repos (
    slug          TEXT PRIMARY KEY,
    display_name  TEXT NOT NULL,
    category      TEXT NOT NULL,
    description   TEXT NOT NULL DEFAULT '',
    homepage      TEXT
);

CREATE TABLE IF NOT EXISTS snapshots (
    repo_slug    TEXT NOT NULL REFERENCES repos(slug) ON DELETE CASCADE,
    captured_at  TEXT NOT NULL,
    stars        INTEGER NOT NULL,
    forks        INTEGER NOT NULL,
    open_issues  INTEGER NOT NULL,
    watchers     INTEGER NOT NULL,
    PRIMARY KEY (repo_slug, captured_at)
);

CREATE INDEX IF NOT EXISTS idx_snapshots_slug_time
    ON snapshots (repo_slug, captured_at);
"""


class Store:
    """Synchronous SQLite-backed persistence for repos and snapshots.

    Args:
        db_path: Path to the SQLite file. Parent directories are created on
            :meth:`init_schema`. Use ``":memory:"`` for an ephemeral DB.
    """

    def __init__(self, db_path: Path | str) -> None:
        self.db_path = db_path
        self._is_memory = str(db_path) == ":memory:"
        # A shared connection is required for in-memory DBs (otherwise each
        # connection gets its own empty database). On-disk DBs open per call.
        self._shared: Optional[sqlite3.Connection] = (
            self._connect() if self._is_memory else None
        )

    # --- connection management --------------------------------------------

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(str(self.db_path))
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON;")
        return conn

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        """Yield a connection, committing on success and rolling back on error."""
        if self._shared is not None:
            conn = self._shared
            try:
                yield conn
                conn.commit()
            except sqlite3.Error as exc:  # pragma: no cover - defensive
                conn.rollback()
                raise StorageError(f"SQLite error: {exc}") from exc
            return

        conn = self._connect()
        try:
            yield conn
            conn.commit()
        except sqlite3.Error as exc:
            conn.rollback()
            raise StorageError(f"SQLite error: {exc}") from exc
        finally:
            conn.close()

    def close(self) -> None:
        """Close the shared connection (no-op for on-disk stores)."""
        if self._shared is not None:
            self._shared.close()
            self._shared = None

    # --- schema / seeding -------------------------------------------------

    def init_schema(self) -> None:
        """Create tables and indexes if they do not already exist."""
        if not self._is_memory:
            Path(self.db_path).parent.mkdir(parents=True, exist_ok=True)
        with self._conn() as conn:
            conn.executescript(_SCHEMA)

    def upsert_repos(self, repos: Iterable[Repo]) -> int:
        """Insert or update repo metadata. Idempotent.

        Args:
            repos: Repos to persist.

        Returns:
            The number of repo rows written.
        """
        rows = [
            (r.slug, r.display_name, r.category, r.description, r.homepage)
            for r in repos
        ]
        if not rows:
            return 0
        with self._conn() as conn:
            conn.executemany(
                """
                INSERT INTO repos (slug, display_name, category, description, homepage)
                VALUES (?, ?, ?, ?, ?)
                ON CONFLICT(slug) DO UPDATE SET
                    display_name = excluded.display_name,
                    category     = excluded.category,
                    description  = excluded.description,
                    homepage     = excluded.homepage
                """,
                rows,
            )
        return len(rows)

    def upsert_snapshot(self, snapshot: Snapshot) -> None:
        """Insert or update a single snapshot. Idempotent on (slug, captured_at)."""
        self.upsert_snapshots([snapshot])

    def upsert_snapshots(self, snapshots: Iterable[Snapshot]) -> int:
        """Insert or update many snapshots in one transaction. Idempotent.

        Args:
            snapshots: Snapshots to persist.

        Returns:
            The number of snapshot rows written.
        """
        rows = [
            (
                s.repo_slug,
                s.captured_at,
                int(s.stars),
                int(s.forks),
                int(s.open_issues),
                int(s.watchers),
            )
            for s in snapshots
        ]
        if not rows:
            return 0
        with self._conn() as conn:
            conn.executemany(
                """
                INSERT INTO snapshots
                    (repo_slug, captured_at, stars, forks, open_issues, watchers)
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(repo_slug, captured_at) DO UPDATE SET
                    stars       = excluded.stars,
                    forks       = excluded.forks,
                    open_issues = excluded.open_issues,
                    watchers    = excluded.watchers
                """,
                rows,
            )
        return len(rows)

    # --- reads ------------------------------------------------------------

    def get_repos(self) -> List[Repo]:
        """Return all stored repos, ordered by slug."""
        with self._conn() as conn:
            cur = conn.execute(
                "SELECT slug, display_name, category, description, homepage "
                "FROM repos ORDER BY slug"
            )
            return [
                Repo(
                    slug=row["slug"],
                    display_name=row["display_name"],
                    category=row["category"],
                    description=row["description"] or "",
                    homepage=row["homepage"],
                )
                for row in cur.fetchall()
            ]

    def get_repo(self, slug: str) -> Optional[Repo]:
        """Return a single stored repo by slug, or ``None`` if absent."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT slug, display_name, category, description, homepage "
                "FROM repos WHERE slug = ?",
                (slug,),
            ).fetchone()
        if row is None:
            return None
        return Repo(
            slug=row["slug"],
            display_name=row["display_name"],
            category=row["category"],
            description=row["description"] or "",
            homepage=row["homepage"],
        )

    def get_snapshots(
        self, slug: str, *, since: Optional[str] = None
    ) -> List[Snapshot]:
        """Return snapshots for a repo, oldest first.

        Args:
            slug: The repo slug.
            since: Optional ISO-8601 lower bound (inclusive). Snapshots with
                ``captured_at >= since`` are returned.

        Returns:
            Chronologically ordered snapshots (possibly empty).
        """
        query = (
            "SELECT repo_slug, captured_at, stars, forks, open_issues, watchers "
            "FROM snapshots WHERE repo_slug = ?"
        )
        params: List[object] = [slug]
        if since is not None:
            query += " AND captured_at >= ?"
            params.append(since)
        query += " ORDER BY captured_at ASC"

        with self._conn() as conn:
            cur = conn.execute(query, params)
            return [
                Snapshot(
                    repo_slug=row["repo_slug"],
                    captured_at=row["captured_at"],
                    stars=row["stars"],
                    forks=row["forks"],
                    open_issues=row["open_issues"],
                    watchers=row["watchers"],
                )
                for row in cur.fetchall()
            ]

    def latest_snapshot(self, slug: str) -> Optional[Snapshot]:
        """Return the most recent snapshot for a repo, or ``None``."""
        with self._conn() as conn:
            row = conn.execute(
                "SELECT repo_slug, captured_at, stars, forks, open_issues, watchers "
                "FROM snapshots WHERE repo_slug = ? "
                "ORDER BY captured_at DESC LIMIT 1",
                (slug,),
            ).fetchone()
        if row is None:
            return None
        return Snapshot(
            repo_slug=row["repo_slug"],
            captured_at=row["captured_at"],
            stars=row["stars"],
            forks=row["forks"],
            open_issues=row["open_issues"],
            watchers=row["watchers"],
        )

    def snapshot_count(self) -> int:
        """Return the total number of stored snapshots (across all repos)."""
        with self._conn() as conn:
            row = conn.execute("SELECT COUNT(*) AS n FROM snapshots").fetchone()
        return int(row["n"])


__all__ = ["Store"]
