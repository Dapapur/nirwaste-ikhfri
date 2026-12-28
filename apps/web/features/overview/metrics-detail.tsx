import type { Item } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { Notes } from "@/components/shared/evidence";
import { formatDate, money, quantity } from "@/lib/format";
import { noteLabel, provenanceLabel } from "@/lib/labels";

export type Metric = {
  name: string;
  value: string | number | null;
  status: "available" | "unavailable";
  unit: string;
  item_id?: string;
  period: Record<string, string>;
  provenance: Record<string, string | number | boolean | null>;
  coverage: Record<string, number>;
  limitations: string[];
};

const names: Record<string, string> = {
  "inventory.physical": "Stok fisik",
  "inventory.usable": "Stok layak pakai",
  "inventory.expired": "Stok kedaluwarsa",
  "inventory.expiring": "Kedaluwarsa besok",
  "demand.total": "Permintaan pada periode",
  "forecast.demand": "Prediksi permintaan",
  "waste.recorded": "Limbah tercatat",
  "risk.projected_expiry": "Proyeksi kedaluwarsa",
  "procurement.estimated_quantity": "Jumlah pengadaan yang diusulkan",
  "procurement.estimated_cost_idr": "Estimasi biaya pengadaan",
  "proposals.pending": "Proposal menunggu keputusan",
  "proposals.approved": "Proposal disetujui",
  "proposals.rejected": "Proposal ditolak",
  "proposals.expired": "Proposal kedaluwarsa",
  "proposals.stale": "Proposal dengan bukti berubah",
  "proposals.decisions.approve": "Keputusan menyetujui",
  "proposals.decisions.reject": "Keputusan menolak",
};

export function metricText(metric: Metric) {
  if (metric.value === null || metric.status !== "available")
    return "Tidak tersedia";
  if (metric.unit === "IDR") return money(Number(metric.value));
  return quantity(
    metric.value,
    ["proposals", "decisions"].includes(metric.unit) ? undefined : metric.unit,
  );
}

function periodText(period: Metric["period"]) {
  if (period.from && period.to)
    return `${formatDate(period.from)} sampai ${formatDate(period.to)}`;
  if (period.as_of) return `Per ${formatDate(period.as_of)}`;
  if (period.cutoff)
    return `${period.horizon_days} hari sejak ${formatDate(period.cutoff)}`;
  return "Tidak tersedia";
}

export function MetricsDetail({
  metrics,
  items,
  limitations,
}: {
  metrics: Metric[];
  items: Item[];
  limitations: string[];
}) {
  return (
    <details className="disclosure">
      <summary>Semua metrik, periode, dan asal data</summary>
      <Notes items={limitations.map(noteLabel)} />
      <DataTable
        wide
        caption="Semua metrik operasional"
        headers={[
          "Metrik",
          "Bahan",
          num("Nilai"),
          "Periode",
          "Asal data",
          "Catatan",
        ]}
      >
        {metrics.map((metric, index) => (
          <tr key={index}>
            <th scope="row">{names[metric.name] ?? metric.name}</th>
            <td>
              {items.find((item) => item.item_id === metric.item_id)?.name ??
                "Seluruh lokasi"}
            </td>
            <td className="num">{metricText(metric)}</td>
            <td>{periodText(metric.period)}</td>
            <td>{provenanceLabel(metric.provenance.kind)}</td>
            <td>
              <small>{metric.limitations.map(noteLabel).join(" ")}</small>
            </td>
          </tr>
        ))}
      </DataTable>
    </details>
  );
}
