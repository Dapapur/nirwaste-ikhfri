"use client";

import { useRef } from "react";
import type { Batch } from "@/app/lib/api";
import { ChartFrame } from "@/components/charts/chart-frame";
import { useChartCursor } from "@/components/charts/use-chart-cursor";
import {
  daysBetween,
  formatDate,
  formatDayMonth,
  quantity,
} from "@/lib/format";
import { statusLabel } from "@/lib/labels";

const WINDOW_DAYS = 14;
const MARKS = [
  [0, "Hari ini"],
  [7, "7 hari"],
  [WINDOW_DAYS, `${WINDOW_DAYS} hari`],
] as const;

export function ShelfAxis() {
  return (
    <span className="shelf-axis">
      {MARKS.map(([day, label]) => (
        <span key={day}>{label}</span>
      ))}
    </span>
  );
}

function describe(batch: Batch, today: string) {
  const left = batch.expiry_on ? daysBetween(today, batch.expiry_on) : null;
  if (left === null)
    return { left, state: "unknown", text: "batas tidak diketahui" };
  const date = formatDayMonth(batch.expiry_on!);
  if (left <= 0) return { left, state: "past", text: `lewat ${date}` };
  if (batch.eligibility !== "eligible")
    return { left, state: "held", text: `batas ${date}, belum layak` };
  return { left, state: left <= 2 ? "soon" : "", text: `batas ${date}` };
}

/**
 * Batches by remaining shelf life, first to expire on top. A bar ends on the
 * first date its batch can no longer be used. One that lasts beyond the axis
 * has no end mark. Hatching means present but not usable, or unknown.
 */
export function ShelfTimeline({
  label,
  batches,
  today,
}: {
  label: string;
  batches: Batch[];
  today: string;
}) {
  const box = useRef<HTMLDivElement>(null);
  const rows = batches
    .filter((batch) => Number(batch.physical_qty) > 0)
    .toSorted((a, b) =>
      (a.expiry_on ?? "9999").localeCompare(b.expiry_on ?? "9999"),
    );
  const cursor = useChartCursor({ count: rows.length, axis: "y" });
  if (!rows.length)
    return <span className="muted small">Tidak ada stok fisik</span>;

  const read = cursor.active === null ? null : rows[cursor.active];
  const left = read && describe(read, today).left;
  return (
    <ChartFrame
      frame={box}
      label={label}
      events={cursor.events}
      reading={
        read && {
          title: read.expiry_on
            ? `Batas pakai ${formatDate(read.expiry_on)}`
            : "Batas pakai tidak diketahui",
          rows: [
            { value: quantity(read.physical_qty, read.unit), label: "fisik" },
            {
              value: quantity(read.usable_qty, read.unit),
              label: "layak pakai",
            },
          ],
          note: [
            left !== null &&
              (left <= 0
                ? "Tidak dapat dipakai"
                : `${left} hari masa pakai tersisa`),
            left !== null && left <= 0
              ? null
              : `status ${statusLabel(read.eligibility).toLowerCase()}`,
          ]
            .filter(Boolean)
            .join(", "),
        }
      }
    >
      <ul className="shelf-timeline">
        {rows.map((batch, index) => {
          const { left, state, text } = describe(batch, today);
          const reach = left === null ? 0 : Math.min(1, left / WINDOW_DAYS);
          return (
            <li
              key={batch.batch_id}
              className={`${state}${left !== null && left > WINDOW_DAYS ? " beyond" : ""}${read === batch ? " read" : ""}`}
              onPointerMove={() => cursor.set(index)}
              onPointerDown={() => cursor.set(index)}
            >
              <i
                style={{ width: `${Math.max(2, reach * 100)}%` }}
                data-anchor={read === batch || undefined}
              />
              <span
                className={
                  // Beside a bar this long the text would leave the panel.
                  reach > (state === "held" ? 0.2 : 0.45) ? "inside" : undefined
                }
              >
                <strong>{quantity(batch.physical_qty, batch.unit)}</strong>{" "}
                {text}
              </span>
            </li>
          );
        })}
      </ul>
    </ChartFrame>
  );
}
