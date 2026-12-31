import type { Tone } from "@/components/charts/tones";

export type MeterPart = { key: string; value: number; tone: Tone };

/**
 * Lengths on one track. It only draws; callers print the exact values, and pass
 * no part for a value that is missing.
 */
export function Meter({
  parts,
  total,
  read,
  onRead,
}: {
  parts: MeterPart[];
  total: number;
  read?: number | null;
  onRead?: (index: number) => void;
}) {
  return (
    <span className="meter" aria-hidden="true">
      {parts.map(({ key, value, tone }, index) =>
        value > 0 && total > 0 ? (
          <i
            key={key}
            className={`tone-${tone}${index === read ? " read" : ""}`}
            data-anchor={index === read || undefined}
            style={{ width: `${Math.min(100, (value / total) * 100)}%` }}
            onPointerMove={onRead && (() => onRead(index))}
            onPointerDown={onRead && (() => onRead(index))}
          />
        ) : null,
      )}
    </span>
  );
}
