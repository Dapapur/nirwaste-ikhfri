"use client";

import { useRef } from "react";
import { ChartFrame } from "@/components/charts/chart-frame";
import type { Reading } from "@/components/charts/chart-tooltip";
import { Meter } from "@/components/charts/meter";
import type { Tone } from "@/components/charts/tones";
import { useChartCursor } from "@/components/charts/use-chart-cursor";

export type BarSegment = {
  key: string;
  /** The server's value. It sets the length and is never added up in print. */
  value: string | number;
  tone: Tone;
  reading: Reading;
};

/** Parts of one quantity in one unit, each readable on its own. */
export function StackedBar({
  label,
  segments,
  total,
}: {
  label: string;
  segments: BarSegment[];
  /** Length of the whole track, in the unit of the segments. */
  total: number;
}) {
  const box = useRef<HTMLDivElement>(null);
  const shown = segments.filter((segment) => Number(segment.value) > 0);
  const cursor = useChartCursor({ count: shown.length });
  if (!shown.length || !(total > 0)) return null;
  return (
    <ChartFrame
      frame={box}
      className="stacked"
      label={label}
      events={cursor.events}
      reading={cursor.active === null ? null : shown[cursor.active].reading}
    >
      <Meter
        parts={shown.map(({ key, value, tone }) => ({
          key,
          value: Number(value),
          tone,
        }))}
        total={total}
        read={cursor.active}
        onRead={cursor.set}
      />
    </ChartFrame>
  );
}
