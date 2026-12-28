"use client";

import { useEffect, useId, useRef, useState, type PointerEvent } from "react";
import { formatDate, formatDayMonth, quantity } from "@/lib/format";

export type ChartPoint = { date: string; value: string };

const DAY = 86_400_000;
const MARGIN = { top: 24, right: 10, bottom: 28, left: 46 };
const time = (date: string) => Date.parse(`${date}T00:00:00Z`);

function axisStep(max: number) {
  const rough = max / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  return ([1, 2, 2.5, 5].find((n) => n * power >= rough) ?? 10) * power;
}

/**
 * Recorded demand is a solid line, a forecast is dashed inside a hatched zone.
 * Missing dates break the line. Callers provide the same values in a table.
 */
export function DemandChart({
  label,
  unit,
  history,
  forecast = [],
  height = 268,
}: {
  label: string;
  unit: string;
  history: ChartPoint[];
  forecast?: ChartPoint[];
  height?: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const hatch = useId();
  const [width, setWidth] = useState(0);
  const [active, setActive] = useState<number | null>(null);

  useEffect(() => {
    if (!box.current) return;
    const observer = new ResizeObserver(([entry]) =>
      setWidth(Math.floor(entry.contentRect.width)),
    );
    observer.observe(box.current);
    return () => observer.disconnect();
  }, []);

  const points = [
    ...history.map((point) => ({ ...point, predicted: false })),
    ...forecast.map((point) => ({ ...point, predicted: true })),
  ];
  const times = points.map((point) => time(point.date));
  const start = Math.min(...times) - DAY / 2;
  const end = Math.max(...times) + DAY / 2;
  const top = Math.max(...points.map((point) => Number(point.value)), 0) || 1;
  const step = axisStep(top);
  const ticks = Array.from(
    { length: Math.ceil(top / step) + 1 },
    (_, index) => index * step,
  );
  const ceiling = ticks[ticks.length - 1];
  const right = width - MARGIN.right;
  const bottom = height - MARGIN.bottom;
  const x = (at: number) =>
    MARGIN.left + ((at - start) / (end - start)) * (right - MARGIN.left);
  const y = (value: number) =>
    bottom - (value / ceiling) * (bottom - MARGIN.top);
  const path = (series: ChartPoint[]) =>
    series
      .map((point, index) => {
        const joined =
          index > 0 && time(point.date) - time(series[index - 1].date) === DAY;
        return `${joined ? "L" : "M"}${x(time(point.date)).toFixed(1)} ${y(Number(point.value)).toFixed(1)}`;
      })
      .join("");
  const isolated = history.filter(
    (point, index) =>
      (index === 0 || time(point.date) - time(history[index - 1].date) > DAY) &&
      (index === history.length - 1 ||
        time(history[index + 1].date) - time(point.date) > DAY),
  );
  const days = Math.round((end - start) / DAY);
  const every = Math.max(
    1,
    Math.ceil(days / Math.max(2, Math.floor((right - MARGIN.left) / 92))),
  );
  const dates = Array.from(
    { length: Math.ceil(days / every) },
    (_, index) => start + DAY / 2 + index * every * DAY,
  );
  const boundary = forecast.length ? x(time(forecast[0].date) - DAY / 2) : null;
  const current = active === null ? null : points[active];

  function track(event: PointerEvent<SVGSVGElement>) {
    const at = event.clientX - event.currentTarget.getBoundingClientRect().left;
    let nearest = 0;
    times.forEach((value, index) => {
      if (Math.abs(x(value) - at) < Math.abs(x(times[nearest]) - at))
        nearest = index;
    });
    setActive(nearest);
  }

  if (!points.length) return null;
  return (
    <div className="chart">
      <div className="chart-head">
        <div className="legend">
          {history.length > 0 && (
            <span>
              <i className="key-line" /> Riwayat
            </span>
          )}
          {forecast.length > 0 && (
            <span>
              <i className="key-dash" /> Prediksi
            </span>
          )}
        </div>
        <span className="chart-readout" aria-hidden="true">
          {current &&
            `${formatDate(current.date)}: ${quantity(current.value, unit)}${current.predicted ? " (prediksi)" : ""}`}
        </span>
      </div>
      <div ref={box} style={{ height }}>
        {width > 0 && (
          <svg
            height={height}
            role="img"
            aria-label={label}
            onPointerMove={track}
            onPointerDown={track}
            onPointerLeave={() => setActive(null)}
          >
            <defs>
              <pattern
                id={hatch}
                width="7"
                height="7"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(-35)"
              >
                <line className="zone-hatch" x1="0" y1="0" x2="0" y2="7" />
              </pattern>
            </defs>
            {boundary !== null && (
              <>
                <rect
                  className="zone"
                  x={boundary}
                  y={MARGIN.top}
                  width={right - boundary}
                  height={bottom - MARGIN.top}
                />
                <rect
                  x={boundary}
                  y={MARGIN.top}
                  width={right - boundary}
                  height={bottom - MARGIN.top}
                  fill={`url(#${hatch})`}
                />
              </>
            )}
            {ticks.map((tick) => (
              <g key={tick}>
                <line
                  className={tick === 0 ? "base-line" : "grid-line"}
                  x1={MARGIN.left}
                  x2={right}
                  y1={y(tick)}
                  y2={y(tick)}
                />
                <text x={MARGIN.left - 8} y={y(tick) + 4} textAnchor="end">
                  {tick.toLocaleString("id-ID")}
                </text>
              </g>
            ))}
            <text x={0} y={12}>
              {unit}
            </text>
            {dates.map((date) => (
              <text key={date} x={x(date)} y={height - 8} textAnchor="middle">
                {formatDayMonth(new Date(date).toISOString().slice(0, 10))}
              </text>
            ))}
            {boundary !== null && (
              <>
                <line
                  className="boundary"
                  x1={boundary}
                  x2={boundary}
                  y1={MARGIN.top - 8}
                  y2={bottom}
                />
                <text x={boundary - 6} y={12} textAnchor="end">
                  Batas riwayat
                </text>
              </>
            )}
            {current && (
              <line
                className="cursor"
                x1={x(time(current.date))}
                x2={x(time(current.date))}
                y1={MARGIN.top}
                y2={bottom}
              />
            )}
            <path className="history" d={path(history)} />
            {isolated.map((point) => (
              <circle
                key={point.date}
                className="history-dot"
                cx={x(time(point.date))}
                cy={y(Number(point.value))}
                r="3"
              />
            ))}
            <path className="forecast" d={path(forecast)} />
            {forecast.map((point) => (
              <circle
                key={point.date}
                className="forecast-dot"
                cx={x(time(point.date))}
                cy={y(Number(point.value))}
                r="3.5"
              />
            ))}
            {current && !current.predicted && (
              <circle
                className="history-dot"
                cx={x(time(current.date))}
                cy={y(Number(current.value))}
                r="4.5"
              />
            )}
          </svg>
        )}
      </div>
    </div>
  );
}
