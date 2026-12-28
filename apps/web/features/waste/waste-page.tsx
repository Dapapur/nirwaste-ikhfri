import { DataTable, num } from "@/components/shared/data-table";
import { Empty, FormField, QuantityInput } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { ShelfLife } from "@/components/shared/stock";
import {
  ItemSelect,
  SourceSelect,
  UnitSelect,
} from "@/features/master-data/selectors";
import type { WasteProps } from "@/features/workspace/types";
import { formatDate, newId, quantity } from "@/lib/format";
import { wasteSourceLabel } from "@/lib/labels";

export function WastePage({
  base,
  canWrite,
  sources,
  items,
  batches,
  metrics,
  selectedItem,
  setSelectedItem,
  busy,
  submit,
  refresh,
  todayDate,
}: WasteProps) {
  const selected = items.find((item) => item.item_id === selectedItem);
  const recorded = metrics.filter(
    (metric) =>
      metric.name === "waste.recorded" && metric.item_id === selectedItem,
  );
  const physicalBatches = batches.filter(
    (batch) => Number(batch.physical_qty) > 0,
  );
  return (
    <>
      <div className="filters">
        <FormField label="Bahan" wide>
          <ItemSelect
            items={items}
            value={selectedItem}
            onChange={setSelectedItem}
          />
        </FormField>
      </div>
      <div className={`workspace ${canWrite ? "" : "single"}`}>
        <div className="stack">
          <section className="block">
            <div className="section-head">
              <h2>Tercatat hari ini</h2>
              <p>Hanya pembuangan yang sudah dicatat, bukan proyeksi.</p>
            </div>
            {recorded.length ? (
              <dl className="facts">
                {recorded.map((metric, index) => (
                  <div key={index}>
                    <dt>{wasteSourceLabel(metric.provenance)}</dt>
                    <dd className="budget-figure">
                      {quantity(metric.value, metric.unit)}
                    </dd>
                  </div>
                ))}
              </dl>
            ) : (
              <Empty>
                Belum ada pembuangan {selected?.name} yang dicatat hari ini.
              </Empty>
            )}
          </section>
          <section className="sheet">
            <div className="section-head">
              <h2>Batch dengan sisa fisik</h2>
            </div>
            {physicalBatches.length ? (
              <DataTable
                wide
                caption={`Batch ${selected?.name ?? ""} dengan sisa fisik`}
                headers={[
                  "Batas pakai",
                  "Kelayakan",
                  num("Fisik"),
                  num("Layak pakai"),
                  "Batch",
                ]}
              >
                {physicalBatches.map((batch) => (
                  <tr key={batch.batch_id}>
                    <td>
                      <ShelfLife
                        received={batch.received_on}
                        expiry={batch.expiry_on}
                        today={todayDate}
                      />
                    </td>
                    <td>
                      <Status
                        value={
                          batch.expiry_on !== null &&
                          batch.expiry_on <= todayDate
                            ? "expired"
                            : batch.eligibility
                        }
                      />
                    </td>
                    <td className="num">
                      <strong>
                        {quantity(batch.physical_qty, batch.unit)}
                      </strong>
                    </td>
                    <td className="num">
                      {quantity(batch.usable_qty, batch.unit)}
                    </td>
                    <td>
                      <code title={batch.batch_id}>
                        {batch.batch_id.slice(0, 8)}
                      </code>
                    </td>
                  </tr>
                ))}
              </DataTable>
            ) : (
              <Empty>Tidak ada batch dengan sisa fisik untuk bahan ini.</Empty>
            )}
          </section>
        </div>
        {canWrite && (
          <aside className="sheet">
            <h2>Catat pembuangan</h2>
            <form
              className="form-stack entry-form"
              onSubmit={(event) =>
                void submit(
                  event,
                  "waste",
                  `${base}waste`,
                  "POST",
                  (data) => ({
                    event_id: newId(),
                    batch_id: data.get("batch_id"),
                    quantity: data.get("quantity"),
                    unit: data.get("unit"),
                    reason: data.get("reason"),
                    occurred_at: new Date().toISOString(),
                    source_id: data.get("source_id"),
                    measurement_kind: data.get("measurement_kind"),
                  }),
                  "Pembuangan tercatat dan stok fisik diperbarui.",
                  refresh,
                )
              }
            >
              <FormField label="Batch">
                <select name="batch_id" required defaultValue="">
                  <option value="" disabled>
                    Pilih batch
                  </option>
                  {physicalBatches.map((batch) => (
                    <option key={batch.batch_id} value={batch.batch_id}>
                      {batch.expiry_on
                        ? `Batas ${formatDate(batch.expiry_on)}`
                        : "Batas tidak diketahui"}
                      , fisik {quantity(batch.physical_qty, batch.unit)}
                    </option>
                  ))}
                </select>
              </FormField>
              <div className="field-pair">
                <FormField label="Jumlah dibuang">
                  <QuantityInput name="quantity" />
                </FormField>
                <FormField label="Satuan">
                  <UnitSelect unit={selected?.unit} />
                </FormField>
                <FormField label="Alasan">
                  <select name="reason">
                    <option value="kedaluwarsa">Kedaluwarsa</option>
                    <option value="rusak">Rusak</option>
                    <option value="kontaminasi">Kontaminasi</option>
                    <option value="lainnya">Lainnya</option>
                  </select>
                </FormField>
                <FormField label="Cara mengukur">
                  <select name="measurement_kind">
                    <option value="measured">Terukur</option>
                    <option value="estimated">Estimasi</option>
                    <option value="simulated">Simulasi</option>
                  </select>
                </FormField>
              </div>
              <FormField label="Sumber data">
                <SourceSelect sources={sources} />
              </FormField>
              <p className="muted small">
                Pencatatan langsung mengurangi stok fisik batch yang dipilih.
              </p>
              <button
                className="button destructive"
                disabled={busy || !physicalBatches.length}
              >
                {busy ? "Menyimpan…" : "Catat pembuangan"}
              </button>
            </form>
          </aside>
        )}
      </div>
    </>
  );
}
