// Shared formatting helpers and visual constants.

import type { Metric } from "./types";

export const METRIC_LABELS: Record<Metric, string> = {
  stars: "Stars",
  forks: "Forks",
  open_issues: "Open issues",
  watchers: "Watchers",
};

export const METRICS: Metric[] = ["stars", "forks", "open_issues", "watchers"];

// Series palette anchored in the brand garnet, extended with restrained,
// distinguishable tones that read as a single warm family on the ink canvas
// (rather than introducing a second saturated accent hue). The first/featured
// series is bright garnet; the rest step through warm-to-neutral.
export const SERIES_COLORS = [
  "#C66B7C", // garnet-400 (brand accent, dark)
  "#D99FAD", // garnet-300
  "#E9B7A6", // warm clay
  "#C9A24B", // muted ochre
  "#8FA0B3", // cool ink-blue
  "#A23B50", // garnet-500 (deep)
  "#B8AEB2", // ink muted
  "#7FA08C", // muted sage
];

/** Compact number, e.g. 138233 -> "138k". */
export function formatCompact(n: number): string {
  return new Intl.NumberFormat("en", { notation: "compact", maximumFractionDigits: 1 }).format(n);
}

/** Full number with thousands separators, e.g. 138233 -> "138,233". */
export function formatFull(n: number): string {
  return new Intl.NumberFormat("en").format(n);
}

export function formatMetricValue(n: number, _metric: Metric): string {
  return formatFull(n);
}

/** Signed change, e.g. 2078 -> "+2,078"; -5 -> "-5". */
export function formatSigned(n: number): string {
  const sign = n > 0 ? "+" : "";
  return `${sign}${formatFull(n)}`;
}

export function formatPercent(n: number): string {
  const sign = n > 0 ? "+" : "";
  return `${sign}${n.toFixed(1)}%`;
}
