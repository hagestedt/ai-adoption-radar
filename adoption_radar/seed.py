"""Deterministic seed-data generator.

Produces ~30 days of *plausible* daily snapshots for the curated basket so the
whole app runs end-to-end **offline**, with no network calls. The numbers are
synthetic but realistic in shape: each repo has a believable current magnitude
and a steady daily growth rate, with small day-to-day jitter and occasional
"spike" days. Stars/forks/watchers grow monotonically; open issues wobble
around a baseline.

Determinism: a fixed RNG seed means re-running the generator reproduces the
exact same dataset, so the committed ``seed_data.json`` and ``sample.db`` are
stable and reviewable in diffs.

This module never imports the network/fetch layer — seeding is purely local.
"""

from __future__ import annotations

import json
import random
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List, Tuple

from .config import DEFAULT_DB_PATH, TRACKED_REPOS
from .models import Snapshot
from .store import Store

#: Fixed seed -> reproducible dataset.
_RNG_SEED = 20260601

#: Default number of days of history to generate.
DEFAULT_DAYS = 30

#: Per-repo (approx current stars, approx avg new stars/day) calibration.
#: Values are illustrative magnitudes for well-known public projects; the seed
#: data is explicitly synthetic and not a claim of exact real counts.
_PROFILES: Dict[str, Tuple[int, int]] = {
    "huggingface/transformers": (138000, 70),
    "ollama/ollama": (104000, 220),
    "langchain-ai/langchain": (97000, 90),
    "comfyanonymous/ComfyUI": (62000, 160),
    "open-webui/open-webui": (61000, 200),
    "langgenius/dify": (58000, 180),
    "ggml-org/llama.cpp": (71000, 85),
    "run-llama/llama_index": (37000, 45),
    "vllm-project/vllm": (33000, 130),
    "microsoft/autogen": (33000, 60),
    "hwchase17/langgraph": (12000, 70),
    "crewAIInc/crewAI": (22000, 90),
}

# Steady structural ratios used to derive forks/issues/watchers from stars.
_FORK_RATIO = 0.16
_WATCHER_RATIO = 0.012
_ISSUE_BASELINE_RATIO = 0.012


def _generate_series(
    rng: random.Random, current_stars: int, daily_gain: int, days: int
) -> List[Tuple[int, int, int, int]]:
    """Generate ``days`` of (stars, forks, open_issues, watchers), oldest first.

    Works backwards from ``current_stars`` so the most recent day matches the
    calibrated magnitude, then walks forward emitting daily values.
    """
    # Reconstruct a believable starting point `days` ago.
    total_growth = daily_gain * (days - 1)
    start_stars = max(1, current_stars - total_growth)

    stars = start_stars
    issue_baseline = int(current_stars * _ISSUE_BASELINE_RATIO) + 50
    series: List[Tuple[int, int, int, int]] = []

    for day in range(days):
        if day > 0:
            # Steady gain + jitter, with an occasional spike day.
            jitter = rng.randint(-daily_gain // 3, daily_gain // 3)
            spike = rng.randint(daily_gain, daily_gain * 4) if rng.random() < 0.08 else 0
            stars += max(0, daily_gain + jitter + spike)

        forks = int(stars * _FORK_RATIO) + rng.randint(-20, 20)
        watchers = int(stars * _WATCHER_RATIO) + rng.randint(-5, 5)
        open_issues = max(0, issue_baseline + rng.randint(-40, 60))
        series.append((stars, max(0, forks), open_issues, max(0, watchers)))

    return series


def build_snapshots(days: int = DEFAULT_DAYS) -> List[Snapshot]:
    """Build the full synthetic snapshot set for the basket.

    Args:
        days: Number of daily snapshots per repo (default 30).

    Returns:
        All snapshots across all repos, with one capture per UTC day at noon.
    """
    rng = random.Random(_RNG_SEED)
    today = datetime.now(timezone.utc).replace(
        hour=12, minute=0, second=0, microsecond=0
    )
    start_day = today - timedelta(days=days - 1)

    snapshots: List[Snapshot] = []
    for repo in TRACKED_REPOS:
        current_stars, daily_gain = _PROFILES.get(repo.slug, (5000, 30))
        series = _generate_series(rng, current_stars, daily_gain, days)
        for i, (stars, forks, open_issues, watchers) in enumerate(series):
            captured = (start_day + timedelta(days=i)).isoformat()
            snapshots.append(
                Snapshot(
                    repo_slug=repo.slug,
                    captured_at=captured,
                    stars=stars,
                    forks=forks,
                    open_issues=open_issues,
                    watchers=watchers,
                )
            )
    return snapshots


def export_seed_json(path: Path, days: int = DEFAULT_DAYS) -> Path:
    """Write the seed snapshots to a JSON file.

    Args:
        path: Destination JSON path.
        days: Days of history to generate.

    Returns:
        The path written.
    """
    snapshots = build_snapshots(days)
    payload = {
        "generated_with_seed": _RNG_SEED,
        "days": days,
        "note": (
            "Synthetic but plausible adoption data for offline demos. "
            "Not exact real-world counts."
        ),
        "repos": [r.to_dict() for r in TRACKED_REPOS],
        "snapshots": [s.to_dict() for s in snapshots],
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return path


def build_sample_db(db_path: Path = DEFAULT_DB_PATH, days: int = DEFAULT_DAYS) -> Path:
    """Build (or rebuild) the committed sample SQLite DB from seed data.

    Args:
        db_path: Destination DB path (defaults to ``data/sample.db``).
        days: Days of history to generate.

    Returns:
        The path of the database written.
    """
    if db_path.exists():
        db_path.unlink()
    store = Store(db_path)
    store.init_schema()
    store.upsert_repos(TRACKED_REPOS)
    store.upsert_snapshots(build_snapshots(days))
    store.close()
    return db_path


def load_seed_json(store: Store, path: Path) -> int:
    """Load a seed JSON file into a store (used for tests / restoring data).

    Args:
        store: An initialized store.
        path: Path to a JSON file produced by :func:`export_seed_json`.

    Returns:
        Number of snapshots loaded.
    """
    data = json.loads(path.read_text(encoding="utf-8"))
    snapshots = [
        Snapshot(
            repo_slug=s["repo_slug"],
            captured_at=s["captured_at"],
            stars=s["stars"],
            forks=s["forks"],
            open_issues=s["open_issues"],
            watchers=s["watchers"],
        )
        for s in data["snapshots"]
    ]
    return store.upsert_snapshots(snapshots)


__all__ = [
    "DEFAULT_DAYS",
    "build_snapshots",
    "export_seed_json",
    "build_sample_db",
    "load_seed_json",
]
