"use client";

import { useId, type PointerEvent } from "react";
import { ChartFrame } from "@/components/charts/chart-frame";
import { ChartLegend } from "@/components/charts/chart-legend";
import { PlotAxes } from "@/components/charts/plot-axes";
import { DAY, dayPlot, dayTime, isoDay } from "@/components/charts/scale";
import { useChartCursor } from "@/components/charts/use-chart-cursor";
import { useChartWidth } from "@/components/charts/use-chart-width";
import { formatDate, quantity } from "@/lib/format";

export type DayRecord = {
  date: string;
  value: string;
  /** Where the record comes from, shown with its value. */
  source?: string;
};

const RADIUS = 5;

function column(x: number, y: number, width: number, bottom: number) {
  const r = Math.min(RADIUS, width / 2, bottom - y);
  return `M${x} ${bottom}V${y + r}Q${x} ${y} ${x + r} ${y}H${x + width - r}Q${x + width} ${y} ${x + width} ${y + r}V${bottom}Z`;
}

/**
 * One column per recorded day. A day without a record is hatched at the base; a
 * recorded zero is a thin line. Records of one day stand side by side, because
 * adding up different sources would invent a value.
 */
export function ColumnChart({
  label,
  unit,
  records,
  height: fullHeight = 320,
  marked,
  onInspect,
}: {
  label: string;
  unit: string;
  /** Ascending by date. Callers provide the same values in a table. */
  records: DayRecord[];
  height?: number;
  /** A day chosen in a linked chart. */
  marked?: string | null;
  onInspect?: (date: string | null) => void;
}) {
  const [box, width] = useChartWidth();
  const hatch = useId();
  const byDate = new Map<string, DayRecord[]>();
  for (const record of records)
    byDate.set(record.date, [...(byDate.get(record.date) ?? []), record]);
  const first = dayTime(records[0]?.date ?? "1970-01-01");
  const last = dayTime(records[records.length - 1]?.date ?? "1970-01-01");
  const days = Array.from({ length: (last - first) / DAY + 1 }, (_, index) =>
    isoDay(first + index * DAY),
  );
  const cursor = useChartCursor({
    count: days.length,
    start: days.length - 1,
    onChange: (index) => onInspect?.(index === null ? null : days[index]),
  });
  if (!records.length) return null;

  const height =
    width > 0 && width < 480 ? Math.min(fullHeight, 260) : fullHeight;
  const plot = dayPlot({
    first,
    last,
    max: Math.max(...records.map((record) => Number(record.value))),
    width,
    height,
  });
  const read = cursor.active === null ? null : days[cursor.active];
  const missing = days.some((day) => !byDate.has(day));

  function track(event: PointerEvent<SVGSVGElement>) {
    cursor.set(
      plot.dayAt(
        event.clientX - event.currentTarget.getBoundingClientRect().left,
      ),
    );
  }

  return (
    <div className="chart">
      {missing && (
        <ChartLegend
          items={[
            { label: "Tercatat", mark: { tone: "stock" } },
            { label: "Tanpa catatan", mark: { tone: "missing" } },
          ]}
        />
      )}
      <ChartFrame
        frame={box}
        label={label}
        events={cursor.events}
        style={{ height }}
        reading={
          read === null
            ? null
            : {
                title: formatDate(read),
                rows: (byDate.get(read) ?? []).map((record) => ({
                  value: quantity(record.value, unit),
                  label: record.source,
                })),
                note: byDate.has(read) ? undefined : "Tidak ada catatan",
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
            <defs>
              <pattern
                id={hatch}
                width="5"
                height="5"
                patternUnits="userSpaceOnUse"
                patternTransform="rotate(25)"
              >
                <line className="hatch" x1="0" x2="0" y1="0" y2="5" />
              </pattern>
            </defs>
            <PlotAxes plot={plot} unit={unit} />
            {days.map((day) => {
              const found = byDate.get(day);
              const centre = plot.x(dayTime(day));
              const state = day === read || day === marked ? "read" : undefined;
              const full = Math.min(24, plot.dayWidth * 0.7);
              if (!found)
                return (
                  <rect
                    key={day}
                    className="gap"
                    data-anchor={day === read || undefined}
                    x={centre - full / 2}
                    y={plot.bottom - 10}
                    width={full}
                    height={10}
                    fill={`url(#${hatch})`}
                  />
                );
              const each = full / found.length;
              return (
                <g
                  key={day}
                  className={state}
                  data-anchor={day === read || undefined}
                >
                  {found.map((record, index) => (
                    <path
                      key={index}
                      className="column"
                      d={column(
                        centre - full / 2 + index * each,
                        Math.min(plot.y(Number(record.value)), plot.bottom - 2),
                        Math.max(1, each - (found.length > 1 ? 1 : 0)),
                        plot.bottom,
                      )}
                    />
                  ))}
                </g>
              );
            })}
          </svg>
        )}
      </ChartFrame>
    </div>
  );
}
