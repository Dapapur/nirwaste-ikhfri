import type { Item } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { Notes } from "@/components/shared/evidence";
import { metricText, type Metric } from "@/features/metrics/metrics";
import { formatDate } from "@/lib/format";
import { noteLabel, provenanceLabel } from "@/lib/labels";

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
