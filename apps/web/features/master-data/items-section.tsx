import { DataTable } from "@/components/shared/data-table";
import { Empty, FormField } from "@/components/shared/forms";
import { SourceSelect, UnitSelect } from "@/features/master-data/selectors";
import type { SharedPage } from "@/features/workspace/types";
import { provenanceLabel } from "@/lib/labels";

export function ItemsSection({
  base,
  canWrite,
  items,
  sources,
  busy,
  submit,
  loadData,
}: SharedPage) {
  return (
    <>
      <section className="sheet">
        <div className="section-head">
          <h2>Bahan</h2>
          <p>Satuan ditetapkan saat bahan dibuat.</p>
        </div>
        {items.length ? (
          <DataTable
            caption="Bahan"
            headers={["Nama", "Satuan", "Asal data", "ID"]}
          >
            {items.map((item) => (
              <tr key={item.item_id}>
                <th scope="row">{item.name}</th>
                <td>{item.unit}</td>
                <td>
                  {provenanceLabel(
                    sources.find(
                      (source) => source.source_id === item.source_id,
                    )?.kind,
                  )}
                </td>
                <td>
                  <code title={item.item_id}>{item.item_id.slice(0, 8)}</code>
                </td>
              </tr>
            ))}
          </DataTable>
        ) : (
          <Empty>
            Belum ada bahan. Daftarkan sumber data, lalu tambahkan bahan
            pertama.
          </Empty>
        )}
      </section>
      {canWrite && (
        <aside className="sheet">
          <h2>Tambah bahan</h2>
          <form
            className="form-stack entry-form"
            onSubmit={(event) =>
              void submit(
                event,
                "item",
                `${base}items`,
                "POST",
                (data) => ({
                  name: data.get("name"),
                  unit: data.get("unit"),
                  source_id: data.get("source_id"),
                  external_id: data.get("external_id") || undefined,
                }),
                "Bahan tercatat.",
                loadData,
              )
            }
          >
            <FormField label="Nama bahan">
              <input name="name" maxLength={200} required />
            </FormField>
            <FormField label="Satuan">
              <UnitSelect />
            </FormField>
            <FormField label="ID pada sumber (opsional)">
              <input name="external_id" maxLength={200} />
            </FormField>
            <FormField label="Sumber data">
              <SourceSelect sources={sources} />
            </FormField>
            <button
              className="button primary"
              disabled={busy || !sources.length}
            >
              Tambah bahan
            </button>
          </form>
        </aside>
      )}
    </>
  );
}
