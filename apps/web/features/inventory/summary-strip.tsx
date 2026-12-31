import { Meter } from "@/components/charts/meter";
import type { Tone } from "@/components/charts/tones";
import {
  isPositive,
  metricText,
  type Metric,
} from "@/features/metrics/metrics";
import { provenanceLabel } from "@/lib/labels";

type Cell = {
  label: string;
  entries: Metric[];
  note?: string;
  bar: Tone;
};

const known = (metric?: Metric) => metric?.status === "available";
const horizon = (metric?: Metric) =>
  metric?.period.horizon_days
    ? `${metric.period.horizon_days} hari ke depan`
    : undefined;

/**
 * Three quantities of one ingredient: projected loss, stock and need. The bars
 * share one scale and disappear when the values are not comparable.
 */
export function SummaryStrip({
  selectedItem,
  named,
}: {
  selectedItem: string;
  named: (name: string, item?: string) => Metric[];
}) {
  const of = (name: string) => named(name, selectedItem);
  const risk = of("risk.projected_expiry");
  const forecast = of("forecast.demand");
  const physical = of("inventory.physical");
  const cells: Cell[] = [
    {
      label: "Proyeksi kedaluwarsa",
      entries: risk,
      note: horizon(risk[0]),
      bar: "expiry",
    },
    {
      label: "Stok layak pakai",
      entries: of("inventory.usable"),
      note:
        physical.length === 1 && known(physical[0])
          ? `dari ${metricText(physical[0])} fisik`
          : undefined,
      bar: "stock",
    },
    {
      label: "Prediksi permintaan",
      entries: forecast,
      note: horizon(forecast[0]),
      bar: "forecast",
    },
  ];
  const scaled = cells.flatMap((cell) =>
    cell.entries.length === 1 && known(cell.entries[0])
      ? [cell.entries[0]]
      : [],
  );
  const comparable = new Set(scaled.map((metric) => metric.unit)).size === 1;
  const longest = Math.max(...scaled.map((metric) => Number(metric.value)), 0);

  return (
    <dl className="summary" aria-label="Ringkasan operasional">
      {cells.map(({ label, entries, note, bar }) => {
        const only = entries.length === 1 ? entries[0] : undefined;
        return (
          <div key={label}>
            <dt>{label}</dt>
            <dd>
              {entries.length ? (
                entries.map((metric, index) => (
                  <strong
                    key={index}
                    className={
                      !known(metric)
                        ? "absent"
                        : bar === "expiry" && isPositive(metric)
                          ? "projected-text"
                          : undefined
                    }
                  >
                    {metricText(metric)}
                    {entries.length > 1 && (
                      <small>{provenanceLabel(metric.provenance.kind)}</small>
                    )}
                  </strong>
                ))
              ) : (
                <strong className="absent">Tidak tersedia</strong>
              )}
              {only && known(only) && comparable && longest > 0 && (
                <Meter
                  total={longest}
                  parts={[{ key: label, value: Number(only.value), tone: bar }]}
                />
              )}
              {note && <small>{note}</small>}
            </dd>
          </div>
        );
      })}
    </dl>
  );
}
