import { DataTable, num } from "@/components/shared/data-table";
import { Status } from "@/components/shared/status";
import type { Risk } from "@/features/analysis/types";
import { formatDate, quantity } from "@/lib/format";

export function ItemRisk({
  row,
  name,
}: {
  row: Risk["items"][number];
  name: string;
}) {
  const facts = [
    ["Proyeksi kedaluwarsa", row.projected_expired_qty],
    ["Permintaan tak terpenuhi", row.unmet_qty],
    ["Layak pakai di awal", row.starting_usable_qty],
    ["Fisik di awal", row.starting_physical_qty],
    ["Layak pakai di akhir", row.ending_usable_qty],
    ["Fisik di akhir", row.ending_physical_qty],
  ] as const;
  return (
    <section className="sheet">
      <div className="section-head">
        <h2>Risiko kedaluwarsa {name}</h2>
        <Status value={row.status} />
        <p>Proyeksi dari stok, barang masuk, dan prediksi permintaan.</p>
      </div>
      <dl className="facts">
        {facts.map(([label, value], index) => (
          <div key={label}>
            <dt>{label}</dt>
            <dd
              className={
                index === 0 && Number(value ?? 0) > 0 ? "risk-text" : undefined
              }
            >
              {quantity(value, row.unit)}
            </dd>
          </div>
        ))}
      </dl>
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
      <details className="disclosure">
        <summary>Pemenuhan permintaan per hari</summary>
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
    </section>
  );
}
