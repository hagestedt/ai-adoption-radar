// AI Adoption Radar — dashboard root.
//
// Owns app state (metric, movers window, which repos are charted) and data
// fetching. Renders a leaderboard, a D3 trend chart for the selected repos, and
// a top-movers panel. Handles loading, error, and empty states explicitly.

import { useCallback, useEffect, useMemo, useState } from "react";
import { ApiError, api } from "./api";
import type { LeaderboardEntry, Metric, Mover, Trend } from "./types";
import { Controls } from "./components/Controls";
import { Leaderboard } from "./components/Leaderboard";
import { TopMovers } from "./components/TopMovers";
import { TrendChart } from "./components/TrendChart";

const TREND_DAYS = 30;
const DEFAULT_SELECTED = 5; // top-N charted by default

export default function App() {
  const [metric, setMetric] = useState<Metric>("stars");
  const [windowDays, setWindowDays] = useState(7);

  const [leaders, setLeaders] = useState<LeaderboardEntry[]>([]);
  const [movers, setMovers] = useState<Mover[]>([]);
  const [trends, setTrends] = useState<Trend[]>([]);
  const [selected, setSelected] = useState<Set<string>>(new Set());

  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [apiVersion, setApiVersion] = useState<string | null>(null);

  // Load leaderboard + movers whenever metric/window changes.
  useEffect(() => {
    let cancelled = false;
    setLoading(true);
    setError(null);

    Promise.all([
      api.health().catch(() => null),
      api.leaderboard(metric),
      api.topMovers(metric, windowDays, 6),
    ])
      .then(([health, lb, mv]) => {
        if (cancelled) return;
        if (health) setApiVersion(health.version);
        setLeaders(lb);
        setMovers(mv);
        // Default selection: top N by the current metric (only on first load
        // or when the prior selection is empty).
        setSelected((prev) => {
          if (prev.size > 0) return prev;
          return new Set(lb.slice(0, DEFAULT_SELECTED).map((e) => e.repo.slug));
        });
      })
      .catch((err: unknown) => {
        if (cancelled) return;
        const msg = err instanceof ApiError ? err.message : String(err);
        setError(msg);
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [metric, windowDays]);

  // Load trends for the selected repos whenever selection or metric changes.
  useEffect(() => {
    let cancelled = false;
    const slugs = [...selected];
    if (slugs.length === 0) {
      setTrends([]);
      return;
    }
    Promise.all(slugs.map((slug) => api.trend(slug, metric, TREND_DAYS).catch(() => null)))
      .then((results) => {
        if (cancelled) return;
        setTrends(results.filter((t): t is Trend => t !== null));
      })
      .catch(() => {
        if (!cancelled) setTrends([]);
      });
    return () => {
      cancelled = true;
    };
  }, [selected, metric]);

  const toggle = useCallback((slug: string) => {
    setSelected((prev) => {
      const next = new Set(prev);
      if (next.has(slug)) next.delete(slug);
      else next.add(slug);
      return next;
    });
  }, []);

  const selectedCount = selected.size;
  const headerSub = useMemo(
    () => (apiVersion ? `Live API v${apiVersion}` : "Public GitHub adoption signals"),
    [apiVersion],
  );

  return (
    <div className="app">
      <header className="app-header">
        <div className="brand">
          <span className="brand-mark" aria-hidden="true">
            ◎
          </span>
          <div>
            <h1>AI Adoption Radar</h1>
            <p className="brand-sub">{headerSub}</p>
          </div>
        </div>
        <Controls
          metric={metric}
          onMetric={setMetric}
          windowDays={windowDays}
          onWindow={setWindowDays}
        />
      </header>

      {error ? (
        <div className="state-banner error" role="alert">
          <strong>Couldn&apos;t load data.</strong> {error}
          <div className="state-hint">
            Start the API with <code>uvicorn api.app:app --port 8000</code> and reload.
          </div>
        </div>
      ) : loading ? (
        <div className="state-banner" role="status">
          Loading adoption signals…
        </div>
      ) : (
        <main className="grid">
          <div className="col-left">
            <Leaderboard
              entries={leaders}
              metric={metric}
              selected={selected}
              onToggle={toggle}
            />
          </div>
          <div className="col-center">
            {selectedCount === 0 ? (
              <div className="panel empty-state">
                <h2>No tools selected</h2>
                <p>Pick one or more tools from the leaderboard to chart their trend.</p>
              </div>
            ) : (
              <div className="panel chart-panel">
                <TrendChart trends={trends} metric={metric} />
              </div>
            )}
          </div>
          <div className="col-right">
            <TopMovers movers={movers} metric={metric} windowDays={windowDays} />
          </div>
        </main>
      )}

      <footer className="app-footer">
        <span>
          A personal showcase by Adam Hagestedt · 100% public data · synthetic seed data for the
          offline demo
        </span>
      </footer>
    </div>
  );
}
