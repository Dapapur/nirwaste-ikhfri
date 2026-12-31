import { Meter } from "@/components/charts/meter";
import { Status } from "@/components/shared/status";
import type { Risk } from "@/features/analysis/types";
import { quantity } from "@/lib/format";

/**
 * Projected expiry and unmet demand of the inspected ingredient. The bars share
 * one scale, and a missing value has no bar.
 */
export function ItemRisk({
  row,
  name,
  horizon,
}: {
  row: Risk["items"][number] | undefined;
  name: string;
  horizon: number;
}) {
  if (!row)
    return (
      <aside className="risk-rail" aria-labelledby="risk-title">
        <h2 id="risk-title">Risiko {name}</h2>
        <p className="empty">Laporan risiko tidak tersedia untuk bahan ini.</p>
      </aside>
    );
  const measures = [
    ["Proyeksi kedaluwarsa", row.projected_expired_qty, "projected", "expiry"],
    ["Permintaan tak terpenuhi", row.unmet_qty, "unmet", "shortage"],
    ["Layak pakai di awal", row.starting_usable_qty, "usable", "stock"],
  ] as const;
  const stock = [
    ["Layak pakai di akhir", row.ending_usable_qty],
    ["Fisik di awal", row.starting_physical_qty],
    ["Fisik di akhir", row.ending_physical_qty],
  ] as const;
  // Widths only. Every printed number is the server's own decimal.
  const longest = Math.max(...measures.map(([, value]) => Number(value ?? 0)));
  return (
    <aside className="risk-rail" aria-labelledby="risk-title">
      <h2 id="risk-title">Risiko {name}</h2>
      <p className="small muted">Proyeksi {horizon} hari</p>
      <dl className="measures">
        {measures.map(([label, value, kind, tone]) => (
          <div key={kind} className={kind}>
            <dt>{label}</dt>
            <dd
              className={
                value === null ? "absent" : Number(value) > 0 ? "some" : ""
              }
            >
              {quantity(value, row.unit)}
              {value !== null && longest > 0 && (
                <Meter
                  total={longest}
                  parts={[{ key: kind, value: Number(value), tone }]}
                />
              )}
              {/* The server's status speaks about expiry, not about shortage. */}
              {kind === "projected" && <Status value={row.status} />}
            </dd>
          </div>
        ))}
      </dl>
      <dl className="rows">
        {stock.map(([label, value]) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd>{quantity(value, row.unit)}</dd>
          </div>
        ))}
      </dl>
    </aside>
  );
}
