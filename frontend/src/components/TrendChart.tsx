// Multi-series D3 line chart of a metric over time.
//
// D3 owns the SVG imperatively inside a React-managed <svg> ref. The chart is
// responsive (re-renders on container resize via ResizeObserver) and includes
// axes, gridlines, a legend, and a hover crosshair with a tooltip that snaps to
// the nearest date using a bisector.

import { useEffect, useRef } from "react";
import * as d3 from "d3";
import type { Metric, Trend } from "../types";
import { METRIC_LABELS, SERIES_COLORS, formatCompact, formatMetricValue } from "../format";

interface TrendChartProps {
  trends: Trend[];
  metric: Metric;
}

interface DatedPoint {
  date: Date;
  value: number;
}

const MARGIN = { top: 16, right: 24, bottom: 32, left: 56 };
const HEIGHT = 360;

export function TrendChart({ trends, metric }: TrendChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const svgRef = useRef<SVGSVGElement | null>(null);

  useEffect(() => {
    const container = containerRef.current;
    const svgEl = svgRef.current;
    if (!container || !svgEl) return;

    const draw = (width: number) => {
      const innerW = Math.max(0, width - MARGIN.left - MARGIN.right);
      const innerH = HEIGHT - MARGIN.top - MARGIN.bottom;

      const series = trends
        .filter((t) => t.points.length > 0)
        .map((t) => ({
          slug: t.repo.slug,
          label: t.repo.display_name,
          values: t.points.map<DatedPoint>((p) => ({
            date: new Date(p.captured_at),
            value: p.value,
          })),
        }));

      const svg = d3.select(svgEl);
      svg.selectAll("*").remove();
      svg.attr("viewBox", `0 0 ${width} ${HEIGHT}`).attr("width", "100%").attr("height", HEIGHT);

      if (series.length === 0 || innerW <= 0) return;

      const allDates = series.flatMap((s) => s.values.map((v) => v.date));
      const allValues = series.flatMap((s) => s.values.map((v) => v.value));

      const x = d3.scaleTime().domain(d3.extent(allDates) as [Date, Date]).range([0, innerW]);
      const yMax = d3.max(allValues) ?? 1;
      const yMin = d3.min(allValues) ?? 0;
      const pad = (yMax - yMin) * 0.08 || yMax * 0.05 || 1;
      const y = d3
        .scaleLinear()
        .domain([Math.max(0, yMin - pad), yMax + pad])
        .nice()
        .range([innerH, 0]);

      const color = d3
        .scaleOrdinal<string>()
        .domain(series.map((s) => s.slug))
        .range(SERIES_COLORS);

      const g = svg.append("g").attr("transform", `translate(${MARGIN.left},${MARGIN.top})`);

      // Gridlines (horizontal).
      g.append("g")
        .attr("class", "grid")
        .selectAll("line")
        .data(y.ticks(5))
        .join("line")
        .attr("x1", 0)
        .attr("x2", innerW)
        .attr("y1", (d) => y(d))
        .attr("y2", (d) => y(d))
        .attr("stroke", "var(--grid)")
        .attr("stroke-dasharray", "3 3");

      // Axes.
      const xAxis = d3
        .axisBottom<Date>(x)
        .ticks(Math.min(6, Math.max(2, Math.floor(innerW / 90))))
        .tickFormat((d) => d3.timeFormat("%b %d")(d as Date));
      g.append("g")
        .attr("transform", `translate(0,${innerH})`)
        .attr("class", "axis")
        .call(xAxis);

      g.append("g")
        .attr("class", "axis")
        .call(d3.axisLeft(y).ticks(5).tickFormat((d) => formatCompact(d as number)));

      // Lines.
      const line = d3
        .line<DatedPoint>()
        .x((d) => x(d.date))
        .y((d) => y(d.value))
        .curve(d3.curveMonotoneX);

      g.selectAll(".series")
        .data(series)
        .join("path")
        .attr("class", "series")
        .attr("fill", "none")
        .attr("stroke", (s) => color(s.slug))
        .attr("stroke-width", 2.25)
        .attr("stroke-linejoin", "round")
        .attr("stroke-linecap", "round")
        .attr("d", (s) => line(s.values));

      // Hover interaction: crosshair + per-series dots + tooltip.
      const bisect = d3.bisector<DatedPoint, Date>((d) => d.date).center;
      const focus = g.append("g").style("display", "none");
      focus
        .append("line")
        .attr("class", "crosshair")
        .attr("y1", 0)
        .attr("y2", innerH)
        .attr("stroke", "var(--text-subtle)")
        .attr("stroke-width", 1);
      const dots = focus
        .selectAll("circle")
        .data(series)
        .join("circle")
        .attr("r", 4)
        .attr("fill", (s) => color(s.slug))
        .attr("stroke", "var(--canvas)")
        .attr("stroke-width", 1.5);

      const tooltip = d3.select(container).select<HTMLDivElement>(".chart-tooltip");

      svg
        .append("rect")
        .attr("transform", `translate(${MARGIN.left},${MARGIN.top})`)
        .attr("width", innerW)
        .attr("height", innerH)
        .attr("fill", "transparent")
        .on("mouseenter", () => focus.style("display", null))
        .on("mouseleave", () => {
          focus.style("display", "none");
          tooltip.style("opacity", "0");
        })
        .on("mousemove", (event) => {
          const [mx] = d3.pointer(event);
          const date = x.invert(mx);
          focus.select(".crosshair").attr("transform", `translate(${x(date)},0)`);

          const rows = series.map((s) => {
            const i = bisect(s.values, date);
            return { label: s.label, slug: s.slug, point: s.values[i] };
          });
          dots
            .data(rows)
            .attr("cx", (r) => x(r.point.date))
            .attr("cy", (r) => y(r.point.value));

          const when = d3.timeFormat("%b %d, %Y")(rows[0]?.point.date ?? date);
          const body = rows
            .sort((a, b) => b.point.value - a.point.value)
            .map(
              (r) =>
                `<div class="tt-row"><span class="tt-dot" style="background:${color(
                  r.slug,
                )}"></span>${r.label}<b>${formatMetricValue(r.point.value, metric)}</b></div>`,
            )
            .join("");
          tooltip
            .html(`<div class="tt-date">${when}</div>${body}`)
            .style("opacity", "1")
            .style("left", `${Math.min(mx + MARGIN.left + 16, width - 200)}px`)
            .style("top", `${MARGIN.top + 8}px`);
        });
    };

    const ro = new ResizeObserver((entries) => {
      const w = entries[0]?.contentRect.width ?? container.clientWidth;
      draw(w);
    });
    ro.observe(container);
    draw(container.clientWidth);

    return () => ro.disconnect();
  }, [trends, metric]);

  const hasData = trends.some((t) => t.points.length > 0);

  return (
    <div className="chart-wrap" ref={containerRef}>
      <div className="chart-header">
        <h2>{METRIC_LABELS[metric]} over time</h2>
        <div className="legend">
          {trends.map((t, i) => (
            <span className="legend-item" key={t.repo.slug}>
              <span
                className="legend-swatch"
                style={{ background: SERIES_COLORS[i % SERIES_COLORS.length] }}
              />
              {t.repo.display_name}
            </span>
          ))}
        </div>
      </div>
      {!hasData && <div className="empty-inline">No trend data for the current selection.</div>}
      <svg ref={svgRef} role="img" aria-label={`${METRIC_LABELS[metric]} trend chart`} />
      <div className="chart-tooltip" aria-hidden="true" />
    </div>
  );
}
