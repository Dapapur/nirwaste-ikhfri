import type { CSSProperties, ReactNode, RefObject } from "react";
import {
  ChartTooltip,
  readingText,
  type Reading,
} from "@/components/charts/chart-tooltip";
import type { useChartCursor } from "@/components/charts/use-chart-cursor";

/** Focus, name, tooltip and spoken reading, the same for every chart. */
export function ChartFrame({
  frame,
  label,
  events,
  reading,
  className = "",
  style,
  children,
}: {
  frame: RefObject<HTMLDivElement | null>;
  label: string;
  events: ReturnType<typeof useChartCursor>["events"];
  reading: Reading | null;
  className?: string;
  style?: CSSProperties;
  children: ReactNode;
}) {
  return (
    <div
      ref={frame}
      className={`chart-frame ${className}`}
      role="group"
      aria-roledescription="grafik"
      aria-label={`${label}. Tombol panah membaca nilai.`}
      tabIndex={0}
      style={style}
      {...events}
    >
      {children}
      <span className="sr-only" role="status">
        {reading && readingText(reading)}
      </span>
      {reading && <ChartTooltip frame={frame} reading={reading} />}
    </div>
  );
}
