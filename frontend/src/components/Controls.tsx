// Metric + window controls for the dashboard.

import type { Metric } from "../types";
import { METRIC_LABELS, METRICS } from "../format";

interface ControlsProps {
  metric: Metric;
  onMetric: (m: Metric) => void;
  windowDays: number;
  onWindow: (d: number) => void;
}

const WINDOWS = [7, 14, 30];

export function Controls({ metric, onMetric, windowDays, onWindow }: ControlsProps) {
  return (
    <div className="controls">
      <div className="control-group" role="group" aria-label="Metric">
        <span className="control-label">Metric</span>
        <div className="seg">
          {METRICS.map((m) => (
            <button
              key={m}
              type="button"
              className={`seg-btn${m === metric ? " active" : ""}`}
              onClick={() => onMetric(m)}
              aria-pressed={m === metric}
              title={`Rank and trend by ${METRIC_LABELS[m].toLowerCase()}`}
            >
              {METRIC_LABELS[m]}
            </button>
          ))}
        </div>
      </div>
      <div className="control-group" role="group" aria-label="Movers window">
        <span className="control-label">Movers window</span>
        <div className="seg">
          {WINDOWS.map((d) => (
            <button
              key={d}
              type="button"
              className={`seg-btn${d === windowDays ? " active" : ""}`}
              onClick={() => onWindow(d)}
              aria-pressed={d === windowDays}
              title={`Measure change over the last ${d} days`}
            >
              {d}d
            </button>
          ))}
        </div>
      </div>
    </div>
  );
}
