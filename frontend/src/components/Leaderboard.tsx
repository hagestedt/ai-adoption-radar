// Leaderboard panel: tracked tools ranked by the selected metric.

import type { LeaderboardEntry, Metric } from "../types";
import { METRIC_LABELS, formatFull } from "../format";

interface LeaderboardProps {
  entries: LeaderboardEntry[];
  metric: Metric;
  selected: Set<string>;
  onToggle: (slug: string) => void;
}

export function Leaderboard({ entries, metric, selected, onToggle }: LeaderboardProps) {
  const max = entries.length ? Math.max(...entries.map((e) => e.value)) : 1;

  return (
    <section className="panel" aria-labelledby="lb-title">
      <div className="panel-head">
        <h2 id="lb-title">Leaderboard</h2>
        <span className="panel-sub">by {METRIC_LABELS[metric].toLowerCase()}</span>
      </div>
      {entries.length === 0 ? (
        <div className="empty-inline">No data yet.</div>
      ) : (
        <ol className="lb-list">
          {entries.map((e) => {
            const isSel = selected.has(e.repo.slug);
            return (
              <li key={e.repo.slug}>
                <button
                  type="button"
                  className={`lb-row${isSel ? " selected" : ""}`}
                  onClick={() => onToggle(e.repo.slug)}
                  aria-pressed={isSel}
                  title={`${isSel ? "Hide" : "Show"} ${e.repo.display_name} in the chart`}
                >
                  <span className="lb-rank">{e.rank}</span>
                  <span className="lb-name">
                    {e.repo.display_name}
                    <span className="lb-cat">{e.repo.category}</span>
                  </span>
                  <span className="lb-value">{formatFull(e.value)}</span>
                  <span className="lb-bar" aria-hidden="true">
                    <span className="lb-bar-fill" style={{ width: `${(e.value / max) * 100}%` }} />
                  </span>
                </button>
              </li>
            );
          })}
        </ol>
      )}
    </section>
  );
}
