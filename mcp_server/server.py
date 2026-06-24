"""MCP server exposing AI Adoption Radar over the Model Context Protocol.

A thin consumer of :class:`adoption_radar.RadarService`, just like the FastAPI
layer. Each tool opens a short-lived service against the configured database
(``ADOPTION_RADAR_DB`` env var, defaulting to the committed seed DB), calls one
SDK method, and returns plain JSON-friendly data. No analytics logic lives here.

Tools:
    * ``list_tracked_tools``   — the curated basket of AI/agent repos.
    * ``get_adoption_trend``   — a metric time series for one repo.
    * ``top_movers``           — biggest movers in a metric over a window.
    * ``compare_tools``        — side-by-side trend of two repos.

Run over stdio:

    python -m mcp_server.server
"""

from __future__ import annotations

from contextlib import contextmanager
from typing import Any, Dict, Iterator, List

from mcp.server.fastmcp import FastMCP

from adoption_radar import RadarService
from adoption_radar.errors import RadarError
from adoption_radar.models import METRICS

mcp = FastMCP(
    "ai-adoption-radar",
    instructions=(
        "Adoption observability for popular open-source AI/agent developer tools "
        "(LangChain, llama.cpp, Ollama, vLLM, AutoGen, CrewAI, and more), based on "
        "public GitHub signals. Use list_tracked_tools to see the basket, then "
        "get_adoption_trend, top_movers, or compare_tools. Valid metrics: "
        f"{', '.join(METRICS)}."
    ),
)


@contextmanager
def _service() -> Iterator[RadarService]:
    """Open a short-lived RadarService against the configured DB."""
    svc = RadarService.open()
    try:
        yield svc
    finally:
        svc.close()


def _err(exc: RadarError) -> Dict[str, Any]:
    """Render a typed SDK error as a structured payload (never raises)."""
    return {"error": {"code": exc.code, "message": exc.message}}


@mcp.tool(
    title="List tracked AI tools",
    description="List the curated basket of open-source AI/agent tools this radar tracks.",
)
def list_tracked_tools() -> List[Dict[str, Any]]:
    """Return the tracked basket: slug, display name, category, description."""
    with _service() as svc:
        return [r.to_dict() for r in svc.list_tracked_repos()]


@mcp.tool(
    title="Get adoption trend",
    description="Get a time series of a public GitHub metric for one tracked tool.",
)
def get_adoption_trend(
    repo: str, days: int = 30, metric: str = "stars"
) -> Dict[str, Any]:
    """Return a metric time series for ``repo`` over the last ``days``.

    Args:
        repo: A slug (``owner/name``), bare name, or display name from the basket.
        days: Look-back window in days (default 30).
        metric: One of stars, forks, open_issues, watchers (default stars).
    """
    try:
        with _service() as svc:
            return svc.get_trend(repo, since_days=days, metric=metric).to_dict()
    except RadarError as exc:
        return _err(exc)


@mcp.tool(
    title="Top movers",
    description="Rank the tracked tools by their biggest change in a metric over a window.",
)
def top_movers(
    metric: str = "stars", window: int = 7, limit: int = 5, by: str = "absolute"
) -> Any:
    """Return the biggest movers in ``metric`` over the last ``window`` days.

    Args:
        metric: One of stars, forks, open_issues, watchers (default stars).
        window: Window length in days (default 7).
        limit: Maximum number of movers to return (default 5).
        by: Sort by ``absolute`` change or ``percent`` change (default absolute).
    """
    try:
        with _service() as svc:
            movers = svc.top_movers(
                metric=metric, window_days=window, limit=limit, by=by
            )
            return [m.to_dict() for m in movers]
    except RadarError as exc:
        return _err(exc)


@mcp.tool(
    title="Compare two tools",
    description="Compare two tracked tools side by side on one metric over a window.",
)
def compare_tools(
    repo_a: str, repo_b: str, days: int = 30, metric: str = "stars"
) -> Dict[str, Any]:
    """Return a side-by-side trend comparison of two tools.

    Args:
        repo_a: First tool (slug/name/display name).
        repo_b: Second tool (slug/name/display name).
        days: Look-back window in days (default 30).
        metric: One of stars, forks, open_issues, watchers (default stars).
    """
    try:
        with _service() as svc:
            return svc.compare(
                repo_a, repo_b, since_days=days, metric=metric
            ).to_dict()
    except RadarError as exc:
        return _err(exc)


def build_server() -> FastMCP:
    """Return the configured MCP server instance (tools already registered)."""
    return mcp


def main() -> None:
    """Run the MCP server over stdio."""
    mcp.run(transport="stdio")


if __name__ == "__main__":  # pragma: no cover
    main()
