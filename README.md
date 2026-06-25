# AI Adoption Radar

> A personal showcase project by **Adam Hagestedt** — built to demonstrate end-to-end
> ownership of a full-stack data product: data ingestion → storage → SDK → API → UI → MCP.
> 100% public data, clean-room, MIT-licensed.

**AI Adoption Radar** is adoption observability for a curated basket of popular
open-source AI / agent developer tools. It pulls public GitHub signals (stars,
forks, open issues, watchers) for repos like LangChain, llama.cpp, Ollama, vLLM,
AutoGen, and CrewAI, stores daily snapshots in SQLite, exposes a query API, and
visualizes adoption trends.

The whole thing runs **offline out of the box** on a committed seed dataset — no
network, no tokens, no signup. The live scraper refreshes real data when you run it.

---

## Why this exists

It is the same shape as the kind of internal "adoption observability" tooling I
build and lead at work — *scraper → SQLite → FastAPI → React/D3 → MCP* — rebuilt
on entirely public data so it can live in the open. It is deliberately
**SDK-first**: all business logic lives in one reusable Python package, and the
REST API, the MCP server, and the CLI are thin consumers of it. Nothing is
duplicated across layers.

---

## What this demonstrates (for the skeptical reviewer)

The point of this repo is to be *clicked through*. The decisions that separate it from a weekend script:

- **SDK-first, multi-consumer architecture.** All business logic lives in `adoption_radar/`; the REST API, the MCP server, and the CLI are thin consumers that each call one `RadarService` method and hold no analytics logic of their own ([`service.py`](adoption_radar/service.py), [`api/app.py`](api/app.py), [`mcp_server/server.py`](mcp_server/server.py)). Add a fourth interface tomorrow and you write zero new business logic.
- **A typed error contract that maps cleanly to transports.** The SDK raises typed exceptions (`UnknownRepoError`, `RateLimitError`, `InvalidArgumentError`, …); the API translates each to the right HTTP status (404 / 429 / 400 / 500) and the MCP server serializes them to `{error: {code, message}}` ([`errors.py`](adoption_radar/errors.py), [`api/app.py`](api/app.py)). One source of truth, three transports.
- **Idempotent storage.** SQLite with a `(repo_slug, captured_at)` composite key and connection-per-call; re-capturing a snapshot updates rather than duplicates, so the refresh job is safe to re-run ([`store.py`](adoption_radar/store.py)).
- **A hand-rolled D3 chart, not a charting library.** Multi-series line chart with time/linear scales, a bisector that snaps a crosshair + tooltip to the nearest date on hover, monotone-cubic interpolation, and a `ResizeObserver` for responsive redraw ([`frontend/src/components/TrendChart.tsx`](frontend/src/components/TrendChart.tsx)).
- **Deterministic, offline-first.** A fixed-seed generator produces plausible adoption curves so the whole app runs with no network and no tokens; the live scraper is opt-in ([`seed.py`](adoption_radar/seed.py)).

**Verify it in 60 seconds:** `pip install -e ".[dev]" && pytest -q` → **26 passing**. Then `python -m adoption_radar leaderboard --metric stars --limit 5`.

---

## Architecture

```mermaid
flowchart LR
    GH["GitHub REST API\n(public, optional token)"] -->|fetch| SDK

    subgraph SDK["adoption_radar  (core SDK — all business logic)"]
        direction TB
        FETCH["fetch.GitHubClient"]
        STORE["store.Store\n(SQLite)"]
        QUERY["query.QueryService\n(trends · movers · leaderboard)"]
        SVC["service.RadarService\n(facade — the public API)"]
        FETCH --> SVC
        STORE --> SVC
        QUERY --> SVC
    end

    SDK --> API["FastAPI service\n(api/) — thin REST"]
    SDK --> MCP["MCP server\n(mcp_server/) — stdio tools"]
    SDK --> CLI["CLI\n(python -m adoption_radar)"]

    API --> UI["React + D3 dashboard\n(frontend/) — Vite + TS"]
    MCP --> CLAUDE["Claude Desktop / Claude Code"]

    DB[("data/sample.db\nseed_data.json")] <--> STORE
```

**Layering rule:** business logic lives only in `adoption_radar/`. The API
routes, the MCP tools, and the CLI commands all call `RadarService` — they hold
no analytics logic of their own. See [`sdk-reference.md`](./sdk-reference.md) for
the full SDK surface.

---

## Repository layout

```
ai-adoption-radar/
├── adoption_radar/        # Core SDK (the foundation — all business logic)
│   ├── config.py          #   curated repo basket + Settings
│   ├── models.py          #   typed dataclasses (Repo, Snapshot, Trend, ...)
│   ├── errors.py          #   typed exception hierarchy + error codes
│   ├── fetch.py           #   GitHub REST client (unauth or token)
│   ├── store.py           #   SQLite schema + idempotent upserts
│   ├── query.py           #   trends / movers / leaderboard / compare
│   ├── service.py         #   RadarService facade (public entrypoint)
│   ├── seed.py            #   deterministic offline seed-data generator
│   └── __main__.py        #   CLI
├── api/                   # FastAPI service (thin consumer of the SDK)
│   └── app.py
├── mcp_server/            # MCP server (thin consumer of the SDK)
│   └── server.py
├── frontend/              # React + D3 dashboard (Vite + TypeScript)
│   └── src/
├── data/                  # Committed seed dataset (sample.db + seed_data.json)
├── tests/                 # pytest: SDK + API
├── sdk-reference.md       # Full SDK reference (methods, types, errors, examples)
├── pyproject.toml
└── LICENSE
```

---

## Quickstart

### 1. Backend (SDK + API) — runs offline on the seed data

```bash
# from the repo root
uv venv --python 3.11 .venv          # or: python3.11 -m venv .venv
source .venv/bin/activate
uv pip install -e ".[dev]"            # or: pip install -e ".[dev]"

# (optional) rebuild the seed DB; it is already committed under data/
python -m adoption_radar seed

# sanity check the SDK from the CLI
python -m adoption_radar leaderboard --metric stars --limit 5
python -m adoption_radar movers --metric stars --window 7

# start the API against the seed DB
uvicorn api.app:app --reload --port 8000
```

Then:

```bash
curl http://localhost:8000/health
curl http://localhost:8000/api/repos
curl "http://localhost:8000/api/leaderboard?metric=stars&limit=5"
curl "http://localhost:8000/api/top-movers?metric=stars&window=7"
curl "http://localhost:8000/api/trend/ollama?metric=stars&days=30"
```

Interactive API docs: <http://localhost:8000/docs>.

### 2. Frontend (React + D3)

```bash
cd frontend
npm install
npm run dev          # dev server on http://localhost:5173 (proxies /api -> :8000)
# or
npm run build        # production build into frontend/dist
```

The dashboard shows a **leaderboard**, a **D3 stars-over-time line chart** for
selected tools, and a **top movers** panel. It expects the API on
`http://localhost:8000` (configurable via `VITE_API_BASE`).

### 3. Refresh with live data (optional, needs network)

```bash
# Unauthenticated works for low volume (60 req/hr). For headroom:
export GITHUB_TOKEN=ghp_xxx          # a classic/fine-grained token with public repo read
python -m adoption_radar refresh     # fetches all repos and stores a fresh snapshot
```

If you hit GitHub's rate limit, the SDK raises a typed `RateLimitError` and the
app continues to work on whatever data is already stored.

### 4. MCP server (for Claude Desktop / Claude Code)

```bash
uv pip install -e ".[mcp]"
python -m mcp_server.server          # speaks MCP over stdio
```

Register it with Claude Code:

```bash
claude mcp add adoption-radar -- python -m mcp_server.server
```

Or add it to your Claude Desktop config (`claude_desktop_config.json`):

```json
{
  "mcpServers": {
    "adoption-radar": {
      "command": "python",
      "args": ["-m", "mcp_server.server"],
      "env": { "ADOPTION_RADAR_DB": "/absolute/path/to/ai-adoption-radar/data/sample.db" }
    }
  }
}
```

Exposed tools: `list_tracked_tools`, `get_adoption_trend`, `top_movers`,
`compare_tools`. See [`mcp_server/README.md`](./mcp_server/README.md).

---

## Screenshots

> _Placeholder — drop dashboard screenshots here once captured._
>
> | Leaderboard + trend chart | Top movers |
> | --- | --- |
> | `docs/screenshot-dashboard.png` | `docs/screenshot-movers.png` |

---

## Tests

**26 tests, green** — covering the SDK (store upserts, query analytics, error paths, mocked fetch) and the FastAPI endpoints (via `TestClient`).

```bash
source .venv/bin/activate
pytest -q     # 26 passed
```

---

## A note on the data

The committed `data/sample.db` / `data/seed_data.json` are **synthetic but
plausible** — generated deterministically by `adoption_radar/seed.py` so the demo
is reproducible and works without the network. They approximate the *shape* of
real adoption curves; they are not exact real-world counts. Run
`python -m adoption_radar refresh` to populate real numbers from the GitHub API.

---

## License

MIT — see [`LICENSE`](./LICENSE).
