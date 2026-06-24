"""FastAPI service for AI Adoption Radar.

A thin REST layer over :class:`adoption_radar.RadarService`. The app object lives
in :mod:`api.app`.
"""

from .app import app, create_app

__all__ = ["app", "create_app"]
