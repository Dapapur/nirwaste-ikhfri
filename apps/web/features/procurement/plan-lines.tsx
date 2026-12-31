import { DataTable, num } from "@/components/shared/data-table";
import { Notes } from "@/components/shared/evidence";
import { IngredientName } from "@/components/shared/ingredient";
import { Status } from "@/components/shared/status";
import type {
  Plan,
  Supplier,
  SupplierTermRef,
} from "@/features/analysis/types";
import { formatDate, money, quantity } from "@/lib/format";
import { noteLabel } from "@/lib/labels";

export type PlanContext = {
  itemName: (itemId: string) => string;
  /** null while the reference data is loading. */
  suppliers: Supplier[] | null;
  supplierTerms: SupplierTermRef[] | null;
};

export function PlanLines({
  plan,
  itemName,
  suppliers,
  supplierTerms,
}: { plan: Plan } & PlanContext) {
  const notes = new Map<string, string[]>();
  for (const line of plan.lines)
    for (const note of line.limitations)
      notes.set(note, [...(notes.get(note) ?? []), itemName(line.item_id)]);
  const lineNotes = [...notes].map(
    ([note, names]) => `${names.join(", ")}: ${noteLabel(note)}`,
  );
  return (
    <div>
      <DataTable
        wide
        caption="Jumlah yang diusulkan per bahan"
        headers={[
          "Bahan",
          num("Jumlah pesan"),
          num("Biaya"),
          "Pemasok dan kedatangan",
          num("Tak terpenuhi"),
          num("Proyeksi kedaluwarsa"),
        ]}
      >
        {plan.lines.map((line) => (
          <tr key={line.item_id}>
            <th scope="row">
              <IngredientName name={itemName(line.item_id)} size={28} />
              <Status value={line.status} />
            </th>
            <td className="num">
              <strong>{quantity(line.quantity, line.unit)}</strong>
              <small>
                maks. {quantity(plan.order_bounds[line.item_id], line.unit)}
              </small>
            </td>
            <td className="num">
              {money(line.cost_idr)}
              {line.unit_cost_idr !== null && (
                <small>
                  {money(line.unit_cost_idr)} per {line.unit}
                </small>
              )}
            </td>
            <td className="supplier-cell">
              {!line.supplier_id
                ? "Tidak ada pemasok layak"
                : !suppliers
                  ? "Memuat pemasok…"
                  : (suppliers.find(
                      (row) => row.supplier_id === line.supplier_id,
                    )?.name ?? "Pemasok tidak tersedia")}
              <small>
                {line.arrival_on
                  ? `Tiba ${formatDate(line.arrival_on)}`
                  : "Tanggal tiba tidak tersedia"}
                {line.lead_days !== null &&
                  `, waktu tunggu ${line.lead_days} hari`}
              </small>
              {line.pack_qty !== null && (
                <small>
                  Kemasan {quantity(line.pack_qty, line.unit)}, minimum{" "}
                  {quantity(line.min_order_qty, line.unit)}
                </small>
              )}
              {line.supplier_term_id &&
                supplierTerms &&
                !supplierTerms.some(
                  (term) =>
                    term.term_id === line.supplier_term_id &&
                    term.item_id === line.item_id,
                ) && <small>Syarat pemasok sudah tidak tersedia</small>}
            </td>
            <td className="num">
              {quantity(line.projected_unmet_demand, line.unit)}
            </td>
            <td
              className={`num ${Number(line.projected_expiry_waste ?? 0) > 0 ? "projected-text" : ""}`}
            >
              {quantity(line.projected_expiry_waste, line.unit)}
            </td>
          </tr>
        ))}
      </DataTable>
      <Notes items={[...lineNotes, ...plan.limitations.map(noteLabel)]} />
    </div>
  );
}
