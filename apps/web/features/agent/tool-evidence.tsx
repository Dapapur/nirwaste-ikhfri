import type { Item } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { isRecord } from "@/features/agent/agent-protocol";
import { formatDate, formatInstant, money, quantity } from "@/lib/format";
import { statusLabel } from "@/lib/labels";

type Kind = "text" | "date" | "instant" | "money" | "status" | "days" | "flag";

const facts: Record<string, [label: string, kind: Kind]> = {
  as_of: ["Tanggal acuan", "date"],
  cutoff: ["Batas riwayat", "date"],
  horizon_days: ["Rentang", "days"],
  model: ["Model", "text"],
  model_version: ["Versi model", "text"],
  provisional: ["Model sementara", "flag"],
  status: ["Status", "status"],
  budget_idr: ["Anggaran", "money"],
  total_cost_idr: ["Estimasi biaya", "money"],
  remaining_budget_idr: ["Sisa anggaran", "money"],
  expires_at: ["Berlaku sampai", "instant"],
};
const amounts: Record<string, string> = {
  usable_quantity: "Layak pakai",
  physical_quantity: "Fisik",
  horizon_total: "Total prediksi",
  demand_qty: "Permintaan",
  unmet_qty: "Tak terpenuhi",
  projected_expired_qty: "Proyeksi kedaluwarsa",
  ending_physical_qty: "Fisik di akhir",
  quantity: "Jumlah pesan",
  projected_unmet_demand: "Tak terpenuhi",
  projected_expiry_waste: "Proyeksi kedaluwarsa",
};

function read(value: unknown, kind: Kind) {
  if (kind === "money") return money(Number(value));
  if (kind === "date") return formatDate(String(value));
  if (kind === "instant") return formatInstant(String(value));
  if (kind === "status") return statusLabel(String(value));
  if (kind === "days") return `${String(value)} hari`;
  if (kind === "flag") return value ? "Ya" : "Tidak";
  return String(value);
}

/** Shows known fields of one tool result and keeps the full payload auditable. */
export function ToolEvidence({
  value,
  items,
  label,
}: {
  value: Record<string, unknown>;
  items: Item[];
  label: string;
}) {
  const shown = Object.entries(facts).filter(([key]) => value[key] != null);
  const rows = [value.batches, value.items, value.lines]
    .filter(Array.isArray)
    .map((list) => list.filter(isRecord).filter((row) => "item_id" in row))
    .find((list) => list.length > 0);
  const columns = rows
    ? Object.keys(amounts).filter((key) => rows.some((row) => key in row))
    : [];
  const dated = rows?.some((row) => "expiry_on" in row);
  return (
    <>
      <dl className="facts">
        {shown.map(([key, [name, kind]]) => (
          <div key={key}>
            <dt>{name}</dt>
            <dd>{read(value[key], kind)}</dd>
          </div>
        ))}
      </dl>
      {rows && columns.length > 0 && (
        <>
          <DataTable
            caption={`${label} per bahan`}
            headers={[
              "Bahan",
              ...(dated ? ["Batas pakai"] : []),
              ...columns.map((key) => num(amounts[key])),
            ]}
          >
            {rows.map((row, index) => (
              <tr key={index}>
                <th scope="row">
                  {items.find((item) => item.item_id === row.item_id)?.name ??
                    String(row.item_id)}
                </th>
                {dated && (
                  <td className="nowrap">
                    {typeof row.expiry_on === "string"
                      ? formatDate(row.expiry_on)
                      : "Tidak diketahui"}
                  </td>
                )}
                {columns.map((key) => (
                  <td className="num" key={key}>
                    {quantity(
                      row[key] as string | null,
                      typeof row.unit === "string" ? row.unit : undefined,
                    )}
                  </td>
                ))}
              </tr>
            ))}
          </DataTable>
        </>
      )}
      <details className="disclosure">
        <summary>Data lengkap</summary>
        <pre className="raw-json" tabIndex={0} aria-label={`Data ${label}`}>
          {JSON.stringify(value, null, 2)}
        </pre>
      </details>
    </>
  );
}
