// Top movers panel: largest changes in the selected metric over a window.

import type { Metric, Mover } from "../types";
import { METRIC_LABELS, formatPercent, formatSigned } from "../format";

interface TopMoversProps {
  movers: Mover[];
  metric: Metric;
  windowDays: number;
}

export function TopMovers({ movers, metric, windowDays }: TopMoversProps) {
  return (
    <section className="panel" aria-labelledby="tm-title">
      <div className="panel-head">
        <h2 id="tm-title">Top movers</h2>
        <span className="panel-sub">
          {METRIC_LABELS[metric].toLowerCase()} &middot; {windowDays}d
        </span>
      </div>
      {movers.length === 0 ? (
        <div className="empty-inline">Not enough history for movers.</div>
      ) : (
        <ul className="tm-list">
          {movers.map((m) => {
            const up = m.absolute_change >= 0;
            return (
              <li className="tm-row" key={m.repo.slug}>
                <span className="tm-name">{m.repo.display_name}</span>
                <span className={`tm-delta ${up ? "up" : "down"}`}>
                  <span className="tm-arrow" aria-hidden="true">
                    {up ? "▲" : "▼"}
                  </span>
                  {formatSigned(m.absolute_change)}
                </span>
                <span className="tm-pct">{formatPercent(m.percent_change)}</span>
              </li>
            );
          })}
        </ul>
      )}
    </section>
  );
}
