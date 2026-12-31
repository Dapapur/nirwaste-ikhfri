"use client";

import { useRef } from "react";
import { ChartFrame } from "@/components/charts/chart-frame";
import type { DayRecord } from "@/components/charts/column-chart";
import { DAY, dayTime, isoDay, weekStart } from "@/components/charts/scale";
import { useChartCursor } from "@/components/charts/use-chart-cursor";
import { formatDate, formatDayMonth, quantity } from "@/lib/format";

const MAX_WEEKS = 8;
const STEPS = 5;
const weekdays = ["Sen", "Sel", "Rab", "Kam", "Jum", "Sab", "Min"];

/**
 * Records laid out by weekday, five equal steps from zero to the largest one. A
 * hatched day has no record. A day with several records shows their number,
 * because one shade cannot stand for different sources.
 */
export function WeekHeatmap({
  records,
  unit,
  label,
  marked,
  onInspect,
}: {
  /** Ascending by date. Callers provide the same values in a table. */
  records: DayRecord[];
  unit: string;
  label: string;
  /** A day chosen in a linked chart. */
  marked?: string | null;
  onInspect?: (date: string | null) => void;
}) {
  const box = useRef<HTMLDivElement>(null);
  const first = dayTime(records[0]?.date ?? "1970-01-01");
  const last = dayTime(records[records.length - 1]?.date ?? "1970-01-01");
  const start = Math.max(first, weekStart(last) - (MAX_WEEKS - 1) * 7 * DAY);
  const days = Array.from({ length: (last - start) / DAY + 1 }, (_, index) =>
    isoDay(start + index * DAY),
  );
  const cursor = useChartCursor({
    count: days.length,
    axis: "week",
    start: days.length - 1,
    onChange: (index) => onInspect?.(index === null ? null : days[index]),
  });
  if (!records.length) return null;

  const byDate = new Map<string, DayRecord[]>();
  for (const record of records)
    if (dayTime(record.date) >= start)
      byDate.set(record.date, [...(byDate.get(record.date) ?? []), record]);
  const largest = [...byDate.values()]
    .flat()
    .reduce((a, b) => (Number(b.value) > Number(a.value) ? b : a));
  const top = Number(largest.value);
  const level = (value: string) =>
    top > 0
      ? Math.min(STEPS, Math.floor((Number(value) / top) * STEPS) + 1)
      : 1;
  const lead = (start - weekStart(start)) / DAY;
  const read = cursor.active === null ? null : days[cursor.active];

  return (
    <div className="heatmap">
      <ChartFrame
        frame={box}
        label={label}
        events={cursor.events}
        reading={
          read === null
            ? null
            : {
                title: formatDate(read, "full"),
                rows: (byDate.get(read) ?? []).map((record) => ({
                  value: quantity(record.value, unit),
                  label: record.source,
                })),
                note: byDate.has(read) ? undefined : "Tidak ada catatan",
              }
        }
      >
        <div className="heatmap-grid" aria-hidden="true">
          <span />
          {weekdays.map((day) => (
            <span key={day}>{day}</span>
          ))}
          {days.map((day, index) => {
            const found = byDate.get(day);
            const column = (index + lead) % 7;
            return [
              (index === 0 || column === 0) && (
                <span key={`week-${day}`} className="week">
                  {formatDayMonth(isoDay(weekStart(dayTime(day))))}
                </span>
              ),
              <span
                key={day}
                className={`day ${
                  !found
                    ? "tone-missing"
                    : found.length > 1
                      ? "several"
                      : `level-${level(found[0].value)}`
                }${day === read || day === marked ? " read" : ""}`}
                style={{ gridColumn: column + 2 }}
                data-anchor={day === read || undefined}
                onPointerMove={() => cursor.set(index)}
                onPointerDown={() => cursor.set(index)}
              >
                {found &&
                  (found.length > 1
                    ? `${found.length}×`
                    : Number(found[0].value).toLocaleString("id-ID", {
                        maximumFractionDigits: 1,
                      }))}
              </span>,
            ];
          })}
        </div>
      </ChartFrame>
      {start > first && (
        <p className="muted small">Hanya {MAX_WEEKS} minggu terakhir.</p>
      )}
      <p className="heatmap-key">
        0
        <span>
          {Array.from({ length: STEPS }, (_, index) => (
            <i key={index} className={`level-${index + 1}`} />
          ))}
        </span>
        {quantity(largest.value, unit)}
        {days.some((day) => !byDate.has(day)) && (
          <span className="none">
            <i className="tone-missing" /> Tanpa catatan
          </span>
        )}
      </p>
    </div>
  );
}
