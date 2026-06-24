// Typed client for the AI Adoption Radar REST API.
//
// In dev, requests go to relative paths (/api/...) which Vite proxies to the
// FastAPI server on :8000. Override the base with VITE_API_BASE for a hosted
// backend.

import type { LeaderboardEntry, Metric, Mover, Repo, Trend } from "./types";

const BASE = (import.meta.env.VITE_API_BASE ?? "").replace(/\/$/, "");

/** Error thrown for non-2xx API responses, carrying the SDK error code. */
export class ApiError extends Error {
  code: string;
  status: number;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

async function getJSON<T>(path: string): Promise<T> {
  let resp: Response;
  try {
    resp = await fetch(`${BASE}${path}`, {
      headers: { Accept: "application/json" },
    });
  } catch (err) {
    throw new ApiError(0, "network_error", `Cannot reach the API. Is it running? (${String(err)})`);
  }
  if (!resp.ok) {
    let code = "http_error";
    let message = `Request failed with status ${resp.status}`;
    try {
      const body = await resp.json();
      if (body?.error) {
        code = body.error.code ?? code;
        message = body.error.message ?? message;
      }
    } catch {
      /* non-JSON error body; keep defaults */
    }
    throw new ApiError(resp.status, code, message);
  }
  return (await resp.json()) as T;
}

export const api = {
  health: () => getJSON<{ status: string; version: string; tracked_repos: number }>("/health"),
  repos: () => getJSON<Repo[]>("/api/repos"),
  leaderboard: (metric: Metric, limit?: number) =>
    getJSON<LeaderboardEntry[]>(
      `/api/leaderboard?metric=${metric}${limit ? `&limit=${limit}` : ""}`,
    ),
  topMovers: (metric: Metric, window = 7, limit = 5, by: "absolute" | "percent" = "absolute") =>
    getJSON<Mover[]>(
      `/api/top-movers?metric=${metric}&window=${window}&limit=${limit}&by=${by}`,
    ),
  trend: (repo: string, metric: Metric, days = 30) =>
    getJSON<Trend>(`/api/trend/${encodeURIComponent(repo)}?metric=${metric}&days=${days}`),
};
