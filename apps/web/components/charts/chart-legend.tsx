import type { Tone } from "@/components/charts/tones";

export type LegendItem = {
  label: string;
  mark: { tone: Tone } | { line: "solid" | "dashed" };
};

/** Every key repeats the shape of its mark, not only the colour. */
export function ChartLegend({ items }: { items: LegendItem[] }) {
  return (
    <ul className="legend">
      {items.map(({ label, mark }) => (
        <li key={label}>
          {"tone" in mark ? (
            <i className={`swatch tone-${mark.tone}`} />
          ) : (
            <svg width={26} height={8} aria-hidden="true">
              <line
                className={mark.line === "dashed" ? "forecast" : "history"}
                x2={26}
                y1={4}
                y2={4}
              />
            </svg>
          )}
          {label}
        </li>
      ))}
    </ul>
  );
}
