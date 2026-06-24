# `adoption_radar` — SDK reference

The complete reference for the **AI Adoption Radar** core SDK. This is the
foundation of the project: all business logic (fetching, storage, analytics)
lives here. The FastAPI service, the MCP server, and the CLI are thin consumers
of this exact API — they hold no analytics logic of their own.

Written so a developer or an AI agent can use the SDK end-to-end without reading
the implementation: every public type, method, and error code is documented with
signatures, examples, and behavior.

- **Module:** `adoption_radar`
- **Python:** >= 3.10
- **Runtime dependency:** `httpx` (the API and MCP extras add `fastapi`/`mcp`)
- **Primary entrypoint:** [`RadarService`](#radarservice)

---

## Contents

1. [Quick start](#quick-start)
2. [Concepts & data flow](#concepts--data-flow)
3. [Configuration](#configuration) — `Settings`, the tracked basket
4. [`RadarService`](#radarservice) — the facade (start here)
5. [Models](#models) — `Repo`, `Snapshot`, `Trend`, `Mover`, `LeaderboardEntry`, `Comparison`
6. [Errors](#errors) — exception hierarchy + error-code table
7. [Lower-level layers](#lower-level-layers) — `Store`, `GitHubClient`, `QueryService`
8. [Seed data](#seed-data)
9. [Recipes](#recipes)

---

## Quick start

```python
from adoption_radar import RadarService

# Open against the committed seed DB (offline, no network, no token).
radar = RadarService.open()

# Read methods (analytics)
repos = radar.list_tracked_repos()                       # list[Repo]
board = radar.leaderboard(metric="stars", limit=5)       # list[LeaderboardEntry]
trend = radar.get_trend("ollama", since_days=30)         # Trend
movers = radar.top_movers(metric="stars", window_days=7) # list[Mover]
cmp = radar.compare("vllm", "llama.cpp", metric="stars") # Comparison

# Write path (live; needs network, optional GITHUB_TOKEN for higher limits)
snapshot = radar.refresh_repo("ollama")                  # Snapshot
snapshots = radar.refresh_all()                          # list[Snapshot]

radar.close()   # or use as a context manager: `with RadarService.open() as radar: ...`
```

Every value returned is a typed dataclass with a `.to_dict()` method that yields
JSON-friendly primitives (this is exactly what the API/MCP serialize).

---

## Concepts & data flow

```
GitHub REST API ──fetch──▶ GitHubClient ──▶ Snapshot ──store──▶ Store (SQLite)
                                                                   │
                                          QueryService ◀──read─────┘
                                                │
                                          RadarService (facade)
                                                │
                            FastAPI · MCP server · CLI  (thin consumers)
```

- A **`Repo`** is a tracked tool in the curated basket (identified by an
  `owner/name` *slug*).
- A **`Snapshot`** is a point-in-time capture of a repo's public metrics.
- A **metric** is one of `"stars"`, `"forks"`, `"open_issues"`, `"watchers"`
  (see `adoption_radar.METRICS`).
- The read methods derive **trends**, **leaderboards**, **movers**, and
  **comparisons** from stored snapshots.

---

## Configuration

### `Settings`

```python
@dataclass(frozen=True)
class Settings:
    db_path: Path = DEFAULT_DB_PATH          # data/sample.db
    github_token: Optional[str] = None       # raises GitHub rate limit when set
    request_timeout: float = 15.0            # per-request HTTP timeout (seconds)
    user_agent: str = "ai-adoption-radar/0.1 (+https://github.com/hagestedt)"
```

#### `Settings.from_env(db_path: Optional[Path] = None) -> Settings`

Build settings from environment variables:

| Env var | Effect |
| --- | --- |
| `GITHUB_TOKEN` | Sent as `Authorization: Bearer …`; raises the GitHub limit from 60 to 5000 req/hr. |
| `ADOPTION_RADAR_DB` | Overrides the SQLite DB path. An explicit `db_path` argument wins over this. |

```python
from adoption_radar import Settings
settings = Settings.from_env()                       # reads env
settings = Settings.from_env(db_path=Path("my.db"))  # explicit override
```

### The tracked basket

```python
from adoption_radar import TRACKED_REPOS, resolve_repo
```

- `TRACKED_REPOS: list[Repo]` — the curated, hardcoded basket (~12 well-known
  public AI/agent repos). This is the single source of truth for "what we track".
- `resolve_repo(identifier: str) -> Optional[Repo]` — resolve a repo by exact
  slug, case-insensitive slug, bare repo name, or display name. Returns `None`
  if nothing matches. (`RadarService`/`QueryService` raise `UnknownRepoError`
  instead of returning `None`.)

```python
resolve_repo("ollama/ollama")   # exact slug
resolve_repo("ollama")          # bare name
resolve_repo("Ollama")          # display name (case-insensitive)
resolve_repo("not-real")        # -> None
```

---

## `RadarService`

The facade and the **single public entrypoint** you should use in almost all
cases. Composes `GitHubClient` (fetch), `Store` (persistence), and
`QueryService` (analytics).

### Construction

#### `RadarService.open(db_path: Optional[Path] = None) -> RadarService` *(classmethod)*

Open a service backed by an on-disk SQLite DB. Initializes the schema and seeds
repo metadata from `TRACKED_REPOS`. Does **not** fetch snapshots — use
`refresh_*` for live data or rely on the committed seed DB.

```python
radar = RadarService.open()                  # default seed DB (data/sample.db)
radar = RadarService.open(Path("custom.db")) # custom location
```

#### `RadarService(store, settings=None, *, client=None)` *(constructor)*

For dependency injection (e.g. tests with an in-memory `Store` and a mocked
`GitHubClient`). Most callers should prefer `.open()`.

```python
from adoption_radar import RadarService, Store, TRACKED_REPOS
store = Store(":memory:"); store.init_schema(); store.upsert_repos(TRACKED_REPOS)
radar = RadarService(store=store)            # offline, in-memory
```

### Read methods (analytics)

All read methods are pure delegations to [`QueryService`](#queryservice); see
there for full semantics. Quick signatures:

| Method | Returns | Notes |
| --- | --- | --- |
| `list_tracked_repos()` | `list[Repo]` | The basket, from storage. |
| `get_trend(identifier, *, since_days=30, metric="stars")` | `Trend` | Time series for one repo. |
| `leaderboard(*, metric="stars", limit=None)` | `list[LeaderboardEntry]` | Ranked by latest value, desc. |
| `top_movers(*, metric="stars", window_days=7, limit=5, by="absolute")` | `list[Mover]` | Biggest change over a window. |
| `compare(identifier_a, identifier_b, *, since_days=30, metric="stars")` | `Comparison` | Two repos side by side. |

```python
radar.get_trend("Ollama", since_days=14, metric="stars")
radar.leaderboard(metric="forks", limit=3)
radar.top_movers(metric="stars", window_days=7, by="percent")
radar.compare("vllm", "llama.cpp", since_days=30, metric="stars")
```

### Write methods (live fetch)

#### `refresh_repo(identifier: str) -> Snapshot`

Fetch and persist a fresh snapshot for one repo (idempotent on `(slug, day)` —
re-running within the same capture timestamp upserts).

- **Raises** `UnknownRepoError`, or a `FetchError` subclass (`RateLimitError`,
  `RepoNotFoundError`, `GitHubHTTPError`, `NetworkError`).

```python
snap = radar.refresh_repo("ollama")
print(snap.stars, snap.captured_at)
```

#### `refresh_all() -> list[Snapshot]`

Fetch and persist fresh snapshots for the whole basket. Stores progress as it
goes; if a fetch fails (e.g. rate limit) the exception propagates but everything
fetched before it is already persisted.

```python
try:
    snaps = radar.refresh_all()
except RateLimitError as e:
    print("Hit the limit; partial data stored.", e.reset_at)
```

### Lifecycle

```python
radar.close()                 # release HTTP client + DB connection
with RadarService.open() as radar:
    ...                       # auto-closed
```

`client` — property returning the lazily-created `GitHubClient` (built on first
access to a write method).

---

## Models

All models are frozen `dataclasses` with a `.to_dict()` method. Import from
`adoption_radar`.

### `METRICS`

```python
METRICS = ("stars", "forks", "open_issues", "watchers")
```

### `Repo`

```python
@dataclass(frozen=True)
class Repo:
    slug: str            # "owner/name", e.g. "langchain-ai/langchain"
    display_name: str    # "LangChain"
    category: str        # "framework" | "inference" | "agents" | "platform"
    description: str = ""
    homepage: Optional[str] = None

    @property
    def owner(self) -> str   # "langchain-ai"
    @property
    def name(self) -> str    # "langchain"
    def to_dict(self) -> dict
```

### `Snapshot`

```python
@dataclass(frozen=True)
class Snapshot:
    repo_slug: str
    captured_at: str     # ISO-8601 UTC, second precision
    stars: int
    forks: int
    open_issues: int     # GitHub counts open issues + open PRs together
    watchers: int

    def metric(self, name: str) -> int   # value of one of METRICS
    def to_dict(self) -> dict
```

### `TrendPoint` and `Trend`

```python
@dataclass(frozen=True)
class TrendPoint:
    captured_at: str
    value: int

@dataclass(frozen=True)
class Trend:
    repo: Repo
    metric: str
    points: list[TrendPoint]     # chronological (oldest first)

    @property
    def latest(self) -> Optional[int]   # most recent value, or None if empty
    def to_dict(self) -> dict           # includes "latest"
```

### `Mover`

```python
@dataclass(frozen=True)
class Mover:
    repo: Repo
    metric: str
    start_value: int
    end_value: int
    absolute_change: int     # end - start
    percent_change: float    # relative to start (0.0 if start == 0)

    def to_dict(self) -> dict   # percent_change rounded to 2 dp
```

### `LeaderboardEntry`

```python
@dataclass(frozen=True)
class LeaderboardEntry:
    rank: int      # 1-based
    repo: Repo
    metric: str
    value: int
    def to_dict(self) -> dict
```

### `Comparison`

```python
@dataclass(frozen=True)
class Comparison:
    metric: str
    repo_a: Trend
    repo_b: Trend
    def to_dict(self) -> dict
```

---

## Errors

All SDK errors subclass **`RadarError`** and carry a stable, machine-readable
`code` (string) and a human-readable `message`. Branch on the type or the code;
never parse messages.

```python
from adoption_radar import RadarError, UnknownRepoError, RateLimitError
try:
    radar.get_trend("nope")
except UnknownRepoError as e:
    print(e.code)      # "unknown_repo"
    print(e.message)   # human-readable
except RadarError as e:
    print(e.code)      # catch-all for any SDK error
```

### Error-code table

| Code | Exception | Raised when | Extra attributes |
| --- | --- | --- | --- |
| `unknown_repo` | `UnknownRepoError` | Identifier not in the tracked basket. | — |
| `no_data` | `NoDataError` | No stored snapshots for a repo/window. | — |
| `invalid_argument` | `InvalidArgumentError` | Bad metric, non-positive `days`/`limit`/`window`, bad `by`. | — |
| `rate_limited` | `RateLimitError` | GitHub API rate limit exhausted. | `reset_at: Optional[int]` (unix secs) |
| `not_found` | `RepoNotFoundError` | GitHub returned 404 for the repo. | — |
| `http_error` | `GitHubHTTPError` | Other non-2xx GitHub response. | `status_code: Optional[int]` |
| `network_error` | `NetworkError` | DNS / connection / timeout failure. | — |
| `storage_error` | `StorageError` | SQLite read/write failure. | — |

### Hierarchy

```
RadarError
├── UnknownRepoError        (unknown_repo)
├── NoDataError             (no_data)
├── InvalidArgumentError    (invalid_argument)
├── StorageError            (storage_error)
└── FetchError              (fetch_error)
    ├── RateLimitError      (rate_limited)
    ├── RepoNotFoundError   (not_found)
    ├── GitHubHTTPError     (http_error)
    └── NetworkError        (network_error)
```

> **HTTP mapping (FastAPI layer):** `unknown_repo`/`no_data` → 404,
> `invalid_argument` → 400, `rate_limited` → 429, everything else → 500. The API
> returns `{"error": {"code": ..., "message": ...}}`.

---

## Lower-level layers

You usually do not need these directly — `RadarService` composes them — but they
are public for advanced use, testing, and dependency injection.

### `Store`

Synchronous SQLite persistence. Connection-per-call (thread-safe); pass
`":memory:"` for an ephemeral DB (a shared connection is kept so the in-memory DB
persists across calls).

```python
from adoption_radar import Store
store = Store("data/sample.db")        # or Store(":memory:")
store.init_schema()                    # create tables/indexes if absent
```

| Method | Returns | Notes |
| --- | --- | --- |
| `init_schema()` | `None` | Creates `repos`, `snapshots`, index. Idempotent. |
| `upsert_repos(repos: Iterable[Repo])` | `int` | Idempotent on `slug`. Returns rows written. |
| `upsert_snapshot(snapshot: Snapshot)` | `None` | Single-row convenience. |
| `upsert_snapshots(snapshots: Iterable[Snapshot])` | `int` | Idempotent on `(repo_slug, captured_at)`. |
| `get_repos()` | `list[Repo]` | Ordered by slug. |
| `get_repo(slug)` | `Optional[Repo]` | — |
| `get_snapshots(slug, *, since=None)` | `list[Snapshot]` | Oldest first; `since` is an inclusive ISO lower bound. |
| `latest_snapshot(slug)` | `Optional[Snapshot]` | Newest snapshot. |
| `snapshot_count()` | `int` | Total rows across all repos. |
| `close()` | `None` | Closes the shared in-memory connection (no-op on disk). |

**Schema**

```sql
CREATE TABLE repos (
    slug TEXT PRIMARY KEY, display_name TEXT NOT NULL, category TEXT NOT NULL,
    description TEXT NOT NULL DEFAULT '', homepage TEXT
);
CREATE TABLE snapshots (
    repo_slug TEXT NOT NULL REFERENCES repos(slug) ON DELETE CASCADE,
    captured_at TEXT NOT NULL,
    stars INTEGER NOT NULL, forks INTEGER NOT NULL,
    open_issues INTEGER NOT NULL, watchers INTEGER NOT NULL,
    PRIMARY KEY (repo_slug, captured_at)
);
```

All storage failures are wrapped as `StorageError`.

### `GitHubClient`

Typed client over the GitHub REST repos endpoint. Works unauthenticated; sends a
bearer token when `Settings.github_token` is set.

```python
from adoption_radar import GitHubClient, Settings, TRACKED_REPOS
client = GitHubClient(Settings.from_env())
snap = client.fetch_snapshot(TRACKED_REPOS[0])   # Snapshot
client.close()
```

| Method | Returns | Raises |
| --- | --- | --- |
| `fetch_snapshot(repo: Repo)` | `Snapshot` | `RateLimitError`, `RepoNotFoundError`, `GitHubHTTPError`, `NetworkError` |
| `close()` | `None` | — |

For testing, inject a custom `httpx.Client`:

```python
import httpx
client = GitHubClient(Settings(), client=httpx.Client(base_url="https://api.github.com"))
```

> **Testing note:** under `respx`/`httpx` version skews where the global
> `@respx.mock` patch does not intercept requests, mount a `respx.Router` as an
> `httpx.MockTransport` on the injected client — `GitHubClient(settings,
> client=httpx.Client(transport=httpx.MockTransport(router.handler)))`. This uses
> the documented client-injection seam and is version-robust.

### `QueryService`

The analytics engine. `RadarService`'s read methods delegate here 1:1.

```python
from adoption_radar import QueryService, Store
q = QueryService(store)
```

| Method | Returns | Raises |
| --- | --- | --- |
| `resolve(identifier)` | `Repo` | `UnknownRepoError` |
| `list_tracked_repos()` | `list[Repo]` | — |
| `get_trend(identifier, *, since_days=30, metric="stars")` | `Trend` | `UnknownRepoError`, `InvalidArgumentError`, `NoDataError` |
| `leaderboard(*, metric="stars", limit=None)` | `list[LeaderboardEntry]` | `InvalidArgumentError` |
| `top_movers(*, metric="stars", window_days=7, limit=5, by="absolute")` | `list[Mover]` | `InvalidArgumentError` |
| `compare(a, b, *, since_days=30, metric="stars")` | `Comparison` | `UnknownRepoError`, `InvalidArgumentError`, `NoDataError` |

**Behavioral notes**

- **`leaderboard`** ranks by each repo's *latest* snapshot value, descending;
  repos with no snapshots are omitted. `rank` starts at 1.
- **`top_movers`** compares each repo's latest value to its value at (or just
  before) the start of the window. The baseline is the newest snapshot at/before
  `window_start`; if none predates the window, the earliest snapshot is used.
  Repos with fewer than 2 snapshots, or where baseline == latest, are skipped.
  `by="absolute"` sorts by raw change; `by="percent"` by percentage change.
- **`get_trend`** returns chronological points and raises `NoDataError` if the
  repo has no snapshots within `since_days`.

---

## Seed data

`adoption_radar.seed` deterministically generates ~30 days of *plausible*
(synthetic, not exact) snapshots so the app runs fully offline. A fixed RNG seed
makes the committed `data/sample.db` and `data/seed_data.json` reproducible.

```python
from adoption_radar.seed import build_snapshots, build_sample_db, export_seed_json

snaps = build_snapshots(days=30)            # list[Snapshot], offline, no network
build_sample_db()                           # (re)write data/sample.db
export_seed_json(Path("data/seed_data.json"))
```

Equivalently from the CLI: `python -m adoption_radar seed`.

| Function | Returns | Purpose |
| --- | --- | --- |
| `build_snapshots(days=30)` | `list[Snapshot]` | Generate the synthetic set in memory. |
| `build_sample_db(db_path=…, days=30)` | `Path` | (Re)build the committed SQLite DB. |
| `export_seed_json(path, days=30)` | `Path` | Write a JSON dump of the seed set. |
| `load_seed_json(store, path)` | `int` | Load a JSON dump into a store. |

---

## Recipes

**Run entirely offline (default):**

```python
from adoption_radar import RadarService
with RadarService.open() as radar:
    for e in radar.leaderboard(metric="stars", limit=10):
        print(f"{e.rank:>2}. {e.repo.display_name:<16} {e.value:,}")
```

**Refresh live data with graceful rate-limit handling:**

```python
import os
from adoption_radar import RadarService, RateLimitError, NetworkError
os.environ.setdefault("GITHUB_TOKEN", "")   # optional; higher limits if set
with RadarService.open() as radar:
    try:
        radar.refresh_all()
    except (RateLimitError, NetworkError) as e:
        print(f"Live refresh unavailable ({e.code}); serving stored data.")
    print("Top mover:", radar.top_movers(window_days=7, limit=1))
```

**Compare two tools and plot elsewhere:**

```python
cmp = radar.compare("vllm", "llama.cpp", since_days=30, metric="stars")
a = [(p.captured_at, p.value) for p in cmp.repo_a.points]
b = [(p.captured_at, p.value) for p in cmp.repo_b.points]
```

**Use a custom database location:**

```python
from pathlib import Path
radar = RadarService.open(Path("/tmp/my-radar.db"))   # schema auto-created + repos seeded
```
