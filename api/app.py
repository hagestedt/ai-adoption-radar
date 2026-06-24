"""FastAPI application — a thin REST layer over the SDK.

Every route delegates to :class:`adoption_radar.RadarService` and serializes the
returned dataclasses via their ``to_dict()`` methods. No analytics logic lives
here; this module only handles HTTP concerns (routing, status codes, CORS,
validation of query params, and mapping SDK errors to HTTP responses).

Run it:

    uvicorn api.app:app --reload --port 8000
"""

from __future__ import annotations

import os
from typing import Optional

from fastapi import Depends, FastAPI, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool

from adoption_radar import RadarService, __version__
from adoption_radar.errors import (
    InvalidArgumentError,
    NoDataError,
    RadarError,
    RateLimitError,
    UnknownRepoError,
)
from adoption_radar.models import METRICS

# Map SDK error codes to HTTP status codes. Anything unlisted -> 500.
_ERROR_STATUS = {
    UnknownRepoError: 404,
    NoDataError: 404,
    InvalidArgumentError: 400,
    RateLimitError: 429,
}


def _status_for(exc: RadarError) -> int:
    for exc_type, status in _ERROR_STATUS.items():
        if isinstance(exc, exc_type):
            return status
    return 500


def get_service() -> RadarService:
    """FastAPI dependency: open a service against the configured DB.

    Honors the ``ADOPTION_RADAR_DB`` env var via ``Settings.from_env``; defaults
    to the committed seed database. A fresh, cheap connection-per-request store
    keeps things thread-safe under uvicorn's worker pool.
    """
    service = RadarService.open()
    try:
        yield service
    finally:
        service.close()


def create_app() -> FastAPI:
    """Application factory. Returns a configured :class:`FastAPI` instance."""
    app = FastAPI(
        title="AI Adoption Radar API",
        version=__version__,
        description=(
            "Adoption observability for a curated basket of open-source AI/agent "
            "developer tools, served over public GitHub data. Thin REST layer over "
            "the adoption_radar SDK."
        ),
    )

    # CORS: open for local dev (Vite on :5173, etc.). Override via env in prod.
    origins_env = os.environ.get("ADOPTION_RADAR_CORS_ORIGINS", "*")
    origins = [o.strip() for o in origins_env.split(",")] if origins_env else ["*"]
    app.add_middleware(
        CORSMiddleware,
        allow_origins=origins,
        allow_credentials=False,
        allow_methods=["GET"],
        allow_headers=["*"],
    )

    @app.exception_handler(RadarError)
    async def _radar_error_handler(_: Request, exc: RadarError) -> JSONResponse:
        """Translate typed SDK errors into structured JSON HTTP responses."""
        return JSONResponse(
            status_code=_status_for(exc),
            content={"error": {"code": exc.code, "message": exc.message}},
        )

    @app.get("/health", tags=["meta"], summary="Liveness + data summary")
    async def health(service: RadarService = Depends(get_service)) -> dict:
        """Return service health and a quick summary of stored data."""
        repos = await run_in_threadpool(service.list_tracked_repos)
        return {
            "status": "ok",
            "version": __version__,
            "tracked_repos": len(repos),
            "metrics": list(METRICS),
        }

    @app.get("/api/repos", tags=["data"], summary="List the tracked basket")
    async def list_repos(service: RadarService = Depends(get_service)) -> list:
        """Return the curated basket of tracked repositories."""
        repos = await run_in_threadpool(service.list_tracked_repos)
        return [r.to_dict() for r in repos]

    @app.get("/api/leaderboard", tags=["data"], summary="Rank repos by a metric")
    async def leaderboard(
        service: RadarService = Depends(get_service),
        metric: str = Query("stars", description=f"One of: {', '.join(METRICS)}"),
        limit: Optional[int] = Query(None, ge=1, le=100),
    ) -> list:
        """Return repos ranked by the latest value of ``metric``, descending."""
        board = await run_in_threadpool(
            service.leaderboard, metric=metric, limit=limit
        )
        return [e.to_dict() for e in board]

    @app.get("/api/top-movers", tags=["data"], summary="Biggest movers in a window")
    async def top_movers(
        service: RadarService = Depends(get_service),
        metric: str = Query("stars", description=f"One of: {', '.join(METRICS)}"),
        window: int = Query(7, ge=1, le=365, description="Window length in days."),
        limit: int = Query(5, ge=1, le=50),
        by: str = Query("absolute", pattern="^(absolute|percent)$"),
    ) -> list:
        """Return the repos with the largest change in ``metric`` over a window."""
        movers = await run_in_threadpool(
            service.top_movers,
            metric=metric,
            window_days=window,
            limit=limit,
            by=by,
        )
        return [m.to_dict() for m in movers]

    @app.get(
        "/api/trend/{repo:path}",
        tags=["data"],
        summary="Metric time series for one repo",
    )
    async def trend(
        repo: str,
        service: RadarService = Depends(get_service),
        metric: str = Query("stars", description=f"One of: {', '.join(METRICS)}"),
        days: int = Query(30, ge=1, le=365, description="Look-back window in days."),
    ) -> dict:
        """Return a metric time series for ``repo`` (slug, name, or display name)."""
        result = await run_in_threadpool(
            service.get_trend, repo, since_days=days, metric=metric
        )
        return result.to_dict()

    @app.get("/api/compare", tags=["data"], summary="Compare two repos on a metric")
    async def compare(
        service: RadarService = Depends(get_service),
        a: str = Query(..., description="First repo (slug/name/display name)."),
        b: str = Query(..., description="Second repo (slug/name/display name)."),
        metric: str = Query("stars", description=f"One of: {', '.join(METRICS)}"),
        days: int = Query(30, ge=1, le=365),
    ) -> dict:
        """Return a side-by-side trend comparison of two repos on one metric."""
        result = await run_in_threadpool(
            service.compare, a, b, since_days=days, metric=metric
        )
        return result.to_dict()

    return app


#: Module-level app instance for ``uvicorn api.app:app``.
app = create_app()
