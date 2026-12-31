"use client";

import { useRef } from "react";
import { ChartFrame } from "@/components/charts/chart-frame";
import { ChartLegend } from "@/components/charts/chart-legend";
import { Meter } from "@/components/charts/meter";
import { useChartCursor } from "@/components/charts/use-chart-cursor";
import type { Risk } from "@/features/analysis/types";
import { formatDate, formatDayMonth, quantity } from "@/lib/format";

/**
 * Projected demand per day, split into the part stock can cover and the part it
 * cannot. A day the server could not project keeps its label and has no bar.
 */
export function DailyFulfilment({
  daily,
  unit,
}: {
  daily: Risk["items"][number]["daily"];
  unit: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const cursor = useChartCursor({
    count: daily.length,
    axis: "y",
    // A month of days scrolls inside the chart, never the page.
    onChange: (index) => {
      const list = box.current?.querySelector("ol");
      const row = index === null ? null : list?.children[index];
      if (!list || !row) return;
      const frame = list.getBoundingClientRect();
      const day = row.getBoundingClientRect();
      list.scrollTop +=
        Math.min(0, day.top - frame.top) +
        Math.max(0, day.bottom - frame.bottom);
    },
  });
  const top = Math.max(...daily.map((day) => Number(day.demand_qty ?? 0)), 0);
  if (!(top > 0)) return null;
  const read = cursor.active === null ? null : daily[cursor.active];
  return (
    <figure className="fulfilment">
      <figcaption>
        <h3>Pemenuhan permintaan per hari</h3>
        <ChartLegend
          items={[
            { label: "Terpenuhi", mark: { tone: "stock" } },
            { label: "Tak terpenuhi", mark: { tone: "shortage" } },
          ]}
        />
      </figcaption>
      <ChartFrame
        frame={box}
        className="fulfilment-days"
        label={`Pemenuhan permintaan per hari dalam ${unit}`}
        events={cursor.events}
        reading={
          read && {
            title: formatDate(read.period),
            rows: [
              {
                value: quantity(read.fulfilled_qty, unit),
                label: "terpenuhi",
                tone: "stock",
              },
              {
                value: quantity(read.unmet_qty, unit),
                label: "tak terpenuhi",
                tone: "shortage",
              },
            ],
          }
        }
      >
        <ol>
          {daily.map((day, index) => (
            <li
              key={day.period}
              className={index === cursor.active ? "read" : undefined}
              data-anchor={index === cursor.active || undefined}
              onPointerMove={() => cursor.set(index)}
              onPointerDown={() => cursor.set(index)}
            >
              <span>{formatDayMonth(day.period)}</span>
              {day.demand_qty === null ? (
                <span />
              ) : (
                <Meter
                  total={top}
                  parts={[
                    {
                      key: "met",
                      value: Number(day.fulfilled_qty ?? 0),
                      tone: "stock",
                    },
                    {
                      key: "unmet",
                      value: Number(day.unmet_qty ?? 0),
                      tone: "shortage",
                    },
                  ]}
                />
              )}
              <strong>{quantity(day.demand_qty, unit)}</strong>
            </li>
          ))}
        </ol>
      </ChartFrame>
    </figure>
  );
}
