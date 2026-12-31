import { useLayoutEffect, useRef, type RefObject } from "react";
import { createPortal } from "react-dom";
import type { Tone } from "@/components/charts/tones";

export type Reading = {
  title: string;
  rows: { value: string; label?: string; tone?: Tone }[];
  note?: string;
};

export const readingText = ({ title, rows, note }: Reading) =>
  [
    title,
    ...rows.map((row) => [row.label, row.value].filter(Boolean).join(" ")),
    note,
  ]
    .filter(Boolean)
    .join(", ");

const GAP = 10;
const EDGE = 8;

/**
 * Points at the element marked `data-anchor` inside the chart. It lives on the
 * body, so scrolling tables and clipped panels cannot cut it off.
 */
export function ChartTooltip({
  frame,
  reading,
}: {
  frame: RefObject<HTMLDivElement | null>;
  reading: Reading;
}) {
  const box = useRef<HTMLDivElement>(null);

  useLayoutEffect(() => {
    const place = () => {
      const mark = frame.current
        ?.querySelector("[data-anchor]")
        ?.getBoundingClientRect();
      if (!mark || !box.current) return;
      const { offsetWidth: width, offsetHeight: height } = box.current;
      const room = document.documentElement.clientWidth - width - EDGE;
      const left = Math.min(
        room,
        Math.max(EDGE, mark.left + mark.width / 2 - width / 2),
      );
      const above = mark.top - height - GAP;
      box.current.style.left = `${left}px`;
      box.current.style.top = `${above >= EDGE ? above : mark.bottom + GAP}px`;
    };
    place();
    window.addEventListener("scroll", place, true);
    window.addEventListener("resize", place);
    return () => {
      window.removeEventListener("scroll", place, true);
      window.removeEventListener("resize", place);
    };
  });

  return createPortal(
    <div ref={box} className="chart-tooltip" aria-hidden="true">
      <p>{reading.title}</p>
      <dl>
        {reading.rows.map((row, index) => (
          <div key={index}>
            <dd>{row.value}</dd>
            {row.label && (
              <dt>
                {row.tone && <i className={`swatch tone-${row.tone}`} />}
                {row.label}
              </dt>
            )}
          </div>
        ))}
      </dl>
      {reading.note && <p>{reading.note}</p>}
    </div>,
    document.body,
  );
}
