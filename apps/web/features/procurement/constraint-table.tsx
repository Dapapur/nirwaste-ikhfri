import type { Item } from "@/app/lib/api";
import { DataTable } from "@/components/shared/data-table";
import { IngredientName } from "@/components/shared/ingredient";

type Values = Record<string, string>;

/** Operator limits per ingredient, shared by the planner and the assistant. */
export function ConstraintTable({
  items,
  priority,
  setPriority,
  bounds,
  setBounds,
  safety,
  setSafety,
}: {
  items: Item[];
  priority: Values;
  setPriority: (value: Values) => void;
  bounds: Values;
  setBounds: (value: Values) => void;
  safety?: Values;
  setSafety?: (value: Values) => void;
}) {
  return (
    <div className="constraint-table">
      <DataTable
        caption="Batas pengadaan per bahan"
        headers={[
          "Bahan",
          "Prioritas",
          "Pembelian maksimum",
          ...(setSafety ? ["Stok aman (opsional)"] : []),
        ]}
      >
        {items.map((item) => (
          <tr key={item.item_id}>
            <th scope="row">
              <IngredientName name={`${item.name} (${item.unit})`} size={26} />
            </th>
            <td>
              <select
                required
                aria-label={`Prioritas ${item.name}`}
                value={priority[item.item_id] ?? ""}
                onChange={(event) =>
                  setPriority({
                    ...priority,
                    [item.item_id]: event.target.value,
                  })
                }
              >
                <option value="">Pilih</option>
                {items.map((_, order) => (
                  <option
                    key={order}
                    value={order + 1}
                    disabled={Object.entries(priority).some(
                      ([id, rank]) =>
                        id !== item.item_id && rank === String(order + 1),
                    )}
                  >
                    {order + 1}
                  </option>
                ))}
              </select>
            </td>
            <td>
              <input
                required
                inputMode="decimal"
                placeholder="0.000"
                aria-label={`Pembelian maksimum ${item.name} dalam ${item.unit}`}
                value={bounds[item.item_id] ?? ""}
                onChange={(event) =>
                  setBounds({ ...bounds, [item.item_id]: event.target.value })
                }
              />
            </td>
            {safety && setSafety && (
              <td>
                <input
                  inputMode="decimal"
                  placeholder="0.000"
                  aria-label={`Stok aman ${item.name} dalam ${item.unit}`}
                  value={safety[item.item_id] ?? ""}
                  onChange={(event) =>
                    setSafety({ ...safety, [item.item_id]: event.target.value })
                  }
                />
              </td>
            )}
          </tr>
        ))}
      </DataTable>
    </div>
  );
}
