"""Command-line interface for AI Adoption Radar.

A thin CLI consumer of :class:`~adoption_radar.service.RadarService`. Useful for
seeding the demo database, refreshing live data, and spot-checking the basket
without starting the API.

Examples:
    python -m adoption_radar seed                 # build data/sample.db + seed_data.json
    python -m adoption_radar repos                # list the tracked basket
    python -m adoption_radar leaderboard --metric stars --limit 5
    python -m adoption_radar movers --metric stars --window 7
    python -m adoption_radar refresh              # live fetch (needs network)
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path
from typing import List, Optional

from . import __version__
from .config import DEFAULT_DB_PATH
from .errors import RadarError
from .seed import build_sample_db, export_seed_json
from .service import RadarService

_SEED_JSON = Path(__file__).resolve().parent.parent / "data" / "seed_data.json"


def _cmd_seed(args: argparse.Namespace) -> int:
    db = build_sample_db(Path(args.db) if args.db else DEFAULT_DB_PATH, days=args.days)
    js = export_seed_json(_SEED_JSON, days=args.days)
    print(f"Built sample DB:   {db}")
    print(f"Wrote seed JSON:   {js}")
    print(f"Days of history:   {args.days}")
    return 0


def _cmd_repos(args: argparse.Namespace) -> int:
    with RadarService.open(Path(args.db) if args.db else None) as radar:
        repos = radar.list_tracked_repos()
        print(f"{len(repos)} tracked repos:")
        for r in repos:
            print(f"  {r.display_name:<16} {r.slug:<32} [{r.category}]")
    return 0


def _cmd_leaderboard(args: argparse.Namespace) -> int:
    with RadarService.open(Path(args.db) if args.db else None) as radar:
        board = radar.leaderboard(metric=args.metric, limit=args.limit)
        if not board:
            print("No data yet. Run `python -m adoption_radar seed` first.")
            return 0
        print(f"Leaderboard by {args.metric}:")
        for e in board:
            print(f"  {e.rank:>2}. {e.repo.display_name:<16} {e.value:>9,}")
    return 0


def _cmd_movers(args: argparse.Namespace) -> int:
    with RadarService.open(Path(args.db) if args.db else None) as radar:
        movers = radar.top_movers(
            metric=args.metric, window_days=args.window, limit=args.limit, by=args.by
        )
        if not movers:
            print("Not enough history for movers. Seed or refresh more data.")
            return 0
        print(f"Top movers ({args.metric}, {args.window}d, by {args.by}):")
        for m in movers:
            print(
                f"  {m.repo.display_name:<16} "
                f"+{m.absolute_change:>7,}  ({m.percent_change:+.1f}%)"
            )
    return 0


def _cmd_refresh(args: argparse.Namespace) -> int:
    with RadarService.open(Path(args.db) if args.db else None) as radar:
        if args.repo:
            snap = radar.refresh_repo(args.repo)
            print(f"Refreshed {snap.repo_slug}: {snap.stars:,} stars")
        else:
            snaps = radar.refresh_all()
            print(f"Refreshed {len(snaps)} repos:")
            for s in snaps:
                print(f"  {s.repo_slug:<32} {s.stars:>9,} stars")
    return 0


def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser for the CLI."""
    parser = argparse.ArgumentParser(
        prog="adoption-radar",
        description="Adoption observability for open-source AI/agent tools.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument("--db", help="Path to the SQLite DB (default: data/sample.db)")
    sub = parser.add_subparsers(dest="command", required=True)

    p_seed = sub.add_parser("seed", help="Build the offline sample DB + seed JSON.")
    p_seed.add_argument("--days", type=int, default=30, help="Days of history.")
    p_seed.set_defaults(func=_cmd_seed)

    p_repos = sub.add_parser("repos", help="List the tracked basket.")
    p_repos.set_defaults(func=_cmd_repos)

    p_board = sub.add_parser("leaderboard", help="Rank repos by a metric.")
    p_board.add_argument("--metric", default="stars")
    p_board.add_argument("--limit", type=int, default=10)
    p_board.set_defaults(func=_cmd_leaderboard)

    p_mov = sub.add_parser("movers", help="Show top movers over a window.")
    p_mov.add_argument("--metric", default="stars")
    p_mov.add_argument("--window", type=int, default=7)
    p_mov.add_argument("--limit", type=int, default=5)
    p_mov.add_argument("--by", choices=["absolute", "percent"], default="absolute")
    p_mov.set_defaults(func=_cmd_movers)

    p_ref = sub.add_parser("refresh", help="Fetch live data from GitHub.")
    p_ref.add_argument("--repo", help="Refresh a single repo (slug/name).")
    p_ref.set_defaults(func=_cmd_refresh)

    return parser


def main(argv: Optional[List[str]] = None) -> int:
    """CLI entrypoint. Returns a process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        return int(args.func(args))
    except RadarError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
