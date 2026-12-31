import { useState } from "react";
import { ColumnsIcon } from "@phosphor-icons/react";
import type { Batch, Item } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { Empty } from "@/components/shared/forms";
import { IngredientName } from "@/components/shared/ingredient";
import { ShelfAxis, ShelfTimeline } from "@/components/charts/shelf-timeline";
import {
  isPositive,
  metricText,
  type Metric,
} from "@/features/metrics/metrics";
import { formatDate } from "@/lib/format";
import { provenanceLabel, wasteSourceLabel } from "@/lib/labels";

const EXPIRY_TONE: Record<string, string> = {
  "inventory.expiring": "danger-text",
  "risk.projected_expiry": "projected-text",
};

function WasteAmount({ metric }: { metric: Metric }) {
  const source = wasteSourceLabel(metric.provenance);
  if (metric.status === "available" && !isPositive(metric))
    return <span className="muted">{source}</span>;
  return (
    <>
      {metricText(metric)}
      <small>{source}</small>
    </>
  );
}

function Amount({ entries }: { entries: Metric[] }) {
  if (!entries.length) return <td className="num">Tidak tersedia</td>;
  return (
    <td className="num">
      {entries.map((metric, index) => (
        <div
          key={index}
          className={isPositive(metric) ? EXPIRY_TONE[metric.name] : undefined}
        >
          {metric.name === "waste.recorded" ? (
            // A zero without any record is shown as "no record", not as a sum.
            <WasteAmount metric={metric} />
          ) : (
            <>
              {metricText(metric)}
              {entries.length > 1 && (
                <small>{provenanceLabel(metric.provenance.kind)}</small>
              )}
            </>
          )}
        </div>
      ))}
    </td>
  );
}

export function StockLedger({
  items,
  batches,
  named,
  cutoff,
  period,
  selectedItem,
  onSelect,
}: {
  items: Item[];
  batches: Record<string, Batch[] | undefined> | null;
  named: (name: string, item?: string) => Metric[];
  cutoff: string;
  period: { from: string; to: string };
  selectedItem: string;
  onSelect: (itemId: string) => void;
}) {
  const [detailed, setDetailed] = useState(false);
  return (
    <section className="band stock-ledger">
      <div className="section-head">
        <div>
          <h2>Kondisi semua bahan</h2>
          <p>
            Posisi {formatDate(cutoff)}. Limbah tercatat{" "}
            {formatDate(period.from)} sampai {formatDate(period.to)}.
          </p>
        </div>
        <div className="ledger-actions">
          <button
            type="button"
            className="button quiet"
            aria-pressed={detailed}
            onClick={() => setDetailed(!detailed)}
          >
            <ColumnsIcon size={18} aria-hidden="true" />
            Kolom rinci
          </button>
        </div>
      </div>
      {items.length ? (
        <DataTable
          wide
          caption="Kondisi persediaan per bahan"
          headers={[
            "Bahan",
            num("Layak pakai"),
            ...(detailed ? [num("Fisik")] : []),
            { label: "Masa pakai batch", content: <ShelfAxis /> },
            ...(detailed ? [num("Kedaluwarsa besok")] : []),
            num("Proyeksi kedaluwarsa"),
            num("Limbah tercatat"),
          ]}
        >
          {items.map((item) => {
            const own = batches?.[item.item_id];
            // No matching batch is only an empty stock when the balance is known.
            const unknown =
              own?.length === 0 &&
              !named("inventory.physical", item.item_id).some(
                (metric) => metric.status === "available",
              );
            return (
              <tr
                key={item.item_id}
                className={item.item_id === selectedItem ? "chosen" : undefined}
              >
                <th scope="row">
                  <button
                    type="button"
                    className="link-button"
                    aria-pressed={item.item_id === selectedItem}
                    onClick={() => onSelect(item.item_id)}
                  >
                    <IngredientName name={item.name} size={28} />
                  </button>
                </th>
                <Amount entries={named("inventory.usable", item.item_id)} />
                {detailed && (
                  <Amount entries={named("inventory.physical", item.item_id)} />
                )}
                <td className="shelf-cell">
                  {own && !unknown ? (
                    <ShelfTimeline
                      label={`Sisa masa pakai batch ${item.name}`}
                      batches={own}
                      today={cutoff}
                    />
                  ) : (
                    <span className="muted small">
                      {batches ? "Batch tidak tersedia" : "Memuat batch…"}
                    </span>
                  )}
                </td>
                {detailed && (
                  <Amount entries={named("inventory.expiring", item.item_id)} />
                )}
                <Amount
                  entries={named("risk.projected_expiry", item.item_id)}
                />
                <Amount entries={named("waste.recorded", item.item_id)} />
              </tr>
            );
          })}
        </DataTable>
      ) : (
        <Empty>
          Belum ada bahan. Tambahkan bahan melalui Data master di halaman
          Persediaan.
        </Empty>
      )}
    </section>
  );
}
