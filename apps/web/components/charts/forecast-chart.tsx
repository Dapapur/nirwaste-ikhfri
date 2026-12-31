"use client";

import type { PointerEvent } from "react";
import { ChartFrame } from "@/components/charts/chart-frame";
import { ChartLegend, type LegendItem } from "@/components/charts/chart-legend";
import { PlotAxes } from "@/components/charts/plot-axes";
import { DAY, dayPlot, dayTime } from "@/components/charts/scale";
import { useChartCursor } from "@/components/charts/use-chart-cursor";
import { useChartWidth } from "@/components/charts/use-chart-width";
import { formatDate, quantity } from "@/lib/format";

export type ChartPoint = { date: string; value: string };

/**
 * Observations are a solid line from point to point, never smoothed. A forecast
 * is dashed inside a tinted zone. Missing dates break the line. No interval is
 * drawn, because the model does not provide one.
 */
export function ForecastChart({
  label,
  unit,
  history,
  forecast = [],
  height: fullHeight = 268,
  historyLabel,
  forecastLabel,
}: {
  label: string;
  unit: string;
  history: ChartPoint[];
  forecast?: ChartPoint[];
  height?: number;
  /** Legend texts, for callers that name the record kind or the model. */
  historyLabel?: string;
  forecastLabel?: string;
}) {
  const [box, width] = useChartWidth();
  const points = [
    ...history.map((point) => ({ ...point, predicted: false })),
    ...forecast.map((point) => ({ ...point, predicted: true })),
  ];
  const cursor = useChartCursor({
    count: points.length,
    start: Math.max(0, history.length - 1),
  });
  if (!points.length) return null;

  // A tall plot on a phone would push the evidence out of sight.
  const height =
    width > 0 && width < 480 ? Math.min(fullHeight, 280) : fullHeight;
  const times = points.map((point) => dayTime(point.date));
  const plot = dayPlot({
    first: Math.min(...times),
    last: Math.max(...times),
    max: Math.max(...points.map((point) => Number(point.value))),
    width,
    height,
  });
  const at = (point: ChartPoint) => ({
    cx: plot.x(dayTime(point.date)),
    cy: plot.y(Number(point.value)),
  });
  const joined = (a?: ChartPoint, b?: ChartPoint) =>
    a && b && dayTime(b.date) - dayTime(a.date) === DAY;
  const path = (series: ChartPoint[]) =>
    series
      .map((point, index) => {
        const { cx, cy } = at(point);
        return `${joined(series[index - 1], point) ? "L" : "M"}${cx.toFixed(1)} ${cy.toFixed(1)}`;
      })
      .join("");
  // A record between two gaps has no line, and the last one meets the forecast.
  const dots = history.filter(
    (point, index) =>
      index === history.length - 1 ||
      (!joined(history[index - 1], point) &&
        !joined(point, history[index + 1])),
  );
  const boundary = forecast.length
    ? plot.x(dayTime(forecast[0].date)) - plot.dayWidth / 2
    : null;
  const current = cursor.active === null ? null : points[cursor.active];
  const legend: LegendItem[] = [
    ...(history.length
      ? [
          {
            label: historyLabel || "Riwayat",
            mark: { line: "solid" as const },
          },
        ]
      : []),
    ...(forecast.length
      ? [
          {
            label: forecastLabel || "Prediksi",
            mark: { line: "dashed" as const },
          },
        ]
      : []),
  ];

  function track(event: PointerEvent<SVGSVGElement>) {
    const x = event.clientX - event.currentTarget.getBoundingClientRect().left;
    const distance = (index: number) => Math.abs(plot.x(times[index]) - x);
    cursor.set(
      times.reduce(
        (nearest, _, index) =>
          distance(index) < distance(nearest) ? index : nearest,
        0,
      ),
    );
  }

  return (
    <div className="chart">
      <ChartLegend items={legend} />
      <ChartFrame
        frame={box}
        label={label}
        events={cursor.events}
        style={{ height }}
        reading={
          current && {
            title: formatDate(current.date),
            rows: [
              {
                value: quantity(current.value, unit),
                label: current.predicted ? "Prediksi" : "Riwayat",
              },
            ],
          }
        }
      >
        {width > 0 && (
          <svg
            height={height}
            aria-hidden="true"
            onPointerMove={track}
            onPointerDown={track}
          >
            {boundary !== null && (
              <rect
                className="zone"
                x={boundary}
                y={plot.top}
                width={plot.right - boundary}
                height={plot.bottom - plot.top}
              />
            )}
            <PlotAxes plot={plot} unit={unit} />
            {boundary !== null && (
              <>
                <line
                  className="boundary"
                  x1={boundary}
                  x2={boundary}
                  y1={plot.top - 10}
                  y2={plot.bottom}
                />
                <text x={boundary - 7} y={12} textAnchor="end">
                  Batas riwayat
                </text>
              </>
            )}
            {current && (
              <line
                className="cursor"
                x1={at(current).cx}
                x2={at(current).cx}
                y1={plot.top}
                y2={plot.bottom}
              />
            )}
            <path className="history" d={path(history)} />
            {dots.map((point) => (
              <circle
                key={point.date}
                className="history-dot"
                {...at(point)}
                r="4"
              />
            ))}
            <path className="forecast" d={path(forecast)} />
            {/* Daily marks only where they stay apart. */}
            {plot.dayWidth >= 12 &&
              forecast.map((point) => (
                <circle
                  key={point.date}
                  className="forecast-dot"
                  {...at(point)}
                  r="3.5"
                />
              ))}
            {current && (
              <circle
                className="read-dot"
                data-anchor
                {...at(current)}
                r="5.5"
              />
            )}
          </svg>
        )}
      </ChartFrame>
    </div>
  );
}
