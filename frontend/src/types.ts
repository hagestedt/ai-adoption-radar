// Types mirroring the SDK's JSON shapes (adoption_radar.models). Kept in sync
// with the FastAPI responses; see sdk-reference.md for the source of truth.

export type Metric = "stars" | "forks" | "open_issues" | "watchers";

export interface Repo {
  slug: string;
  display_name: string;
  category: string;
  description: string;
  homepage: string | null;
}

export interface TrendPoint {
  captured_at: string;
  value: number;
}

export interface Trend {
  repo: Repo;
  metric: Metric;
  points: TrendPoint[];
  latest: number | null;
}

export interface LeaderboardEntry {
  rank: number;
  repo: Repo;
  metric: Metric;
  value: number;
}

export interface Mover {
  repo: Repo;
  metric: Metric;
  start_value: number;
  end_value: number;
  absolute_change: number;
  percent_change: number;
}

export interface ApiErrorBody {
  error: { code: string; message: string };
}
