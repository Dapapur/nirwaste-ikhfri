import { isoDay, type Plot } from "@/components/charts/scale";
import { formatDayMonth } from "@/lib/format";

/** Gridlines, the zero line and dates that sit under the centre of their day. */
export function PlotAxes({ plot, unit }: { plot: Plot; unit: string }) {
  return (
    <g className="axes">
      <text x={plot.left - 10} y={12} textAnchor="end">
        {unit}
      </text>
      {plot.ticks.map((tick) => (
        <g key={tick}>
          <line
            className={tick === 0 ? "zero" : undefined}
            x1={plot.left}
            x2={plot.right}
            y1={plot.y(tick)}
            y2={plot.y(tick)}
          />
          <text x={plot.left - 10} y={plot.y(tick) + 4} textAnchor="end">
            {tick.toLocaleString("id-ID")}
          </text>
        </g>
      ))}
      {plot.dates.map((date) => (
        <g key={date}>
          <line
            className="zero"
            x1={plot.x(date)}
            x2={plot.x(date)}
            y1={plot.bottom}
            y2={plot.bottom + 5}
          />
          {plot.x(date) <= plot.right - 12 && (
            <text x={plot.x(date)} y={plot.bottom + 20} textAnchor="middle">
              {formatDayMonth(isoDay(date))}
            </text>
          )}
        </g>
      ))}
    </g>
  );
}
