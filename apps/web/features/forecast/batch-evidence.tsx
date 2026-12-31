import { DataTable, num } from "@/components/shared/data-table";
import { Empty } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import type { Risk } from "@/features/analysis/types";
import { DailyFulfilment } from "@/features/forecast/daily-fulfilment";
import { formatDate, quantity } from "@/lib/format";

/** The batches and days behind the risk summary of one ingredient. */
export function BatchEvidence({
  row,
  name,
}: {
  row: Risk["items"][number];
  name: string;
}) {
  return (
    <section className="band ruled analysis-split">
      <div>
        <div className="section-head">
          <div>
            <h2>Bukti FEFO per batch</h2>
            <p>
              Proyeksi dari stok, barang masuk terkonfirmasi, dan prediksi
              permintaan.
            </p>
          </div>
        </div>
        {row.batches.length ? (
          <DataTable
            wide
            caption={`Risiko per batch ${name}`}
            headers={[
              "Batas pakai",
              "Asal stok",
              "Status",
              num("Proyeksi kedaluwarsa"),
              num("Fisik di akhir"),
              "ID",
            ]}
          >
            {row.batches.map((batch) => (
              <tr
                key={`${batch.entity_kind}-${batch.batch_id ?? batch.inbound_id}`}
              >
                <td className="nowrap">
                  {batch.expiry_on
                    ? formatDate(batch.expiry_on)
                    : "Tidak diketahui"}
                </td>
                <td>
                  {batch.entity_kind === "inbound" ? "Barang masuk" : "Batch"}
                </td>
                <td>
                  <Status value={batch.status} />
                </td>
                <td className="num">
                  <strong>
                    {quantity(batch.projected_expired_qty, batch.unit)}
                  </strong>
                </td>
                <td className="num">
                  {quantity(batch.ending_physical_qty, batch.unit)}
                </td>
                <td>
                  <code title={batch.batch_id ?? batch.inbound_id ?? undefined}>
                    {(batch.batch_id ?? batch.inbound_id ?? "").slice(0, 8)}
                  </code>
                </td>
              </tr>
            ))}
          </DataTable>
        ) : (
          <Empty>Laporan ini tidak memuat batch untuk {name}.</Empty>
        )}
        <details className="disclosure">
          <summary>Angka pemenuhan per hari</summary>
          <DataTable
            caption={`Pemenuhan harian ${name}`}
            headers={[
              "Tanggal",
              num("Permintaan"),
              num("Terpenuhi"),
              num("Tak terpenuhi"),
            ]}
          >
            {row.daily.map((day) => (
              <tr key={day.period}>
                <td>{formatDate(day.period)}</td>
                <td className="num">{quantity(day.demand_qty, row.unit)}</td>
                <td className="num">{quantity(day.fulfilled_qty, row.unit)}</td>
                <td className="num">{quantity(day.unmet_qty, row.unit)}</td>
              </tr>
            ))}
          </DataTable>
        </details>
      </div>
      <DailyFulfilment daily={row.daily} unit={row.unit} />
    </section>
  );
}
