import { useState } from "react";
import { PageHeader } from "@/components/layout/page-header";
import { DataTable, num } from "@/components/shared/data-table";
import { Empty, FormField, QuantityInput } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { ShelfLife } from "@/components/shared/stock";
import {
  ItemPicker,
  SourceSelect,
  UnitSelect,
} from "@/features/master-data/selectors";
import type { WasteProps } from "@/features/workspace/types";
import { isKnown, isPositive } from "@/features/metrics/metrics";
import { RecordedWaste } from "@/features/waste/recorded-waste";
import { formatDate, newId, quantity } from "@/lib/format";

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
  todayDate,
  pageLoading,
}: WasteProps) {
  // Before the first load starts nothing is known, not even that it is missing.
  const [asked, setAsked] = useState(pageLoading);
  if (pageLoading && !asked) setAsked(true);
  const [chosen, setChosen] = useState("");
  const selected = items.find((item) => item.item_id === selectedItem);
  const recorded = metrics.filter(
    (metric) =>
      metric.name === "waste.recorded" && metric.item_id === selectedItem,
  );
  const physicalBatches = batches.filter(
    (batch) => Number(batch.physical_qty) > 0,
  );
  // A batch that left the list, or another ingredient, clears the choice.
  const batchId = physicalBatches.some((batch) => batch.batch_id === chosen)
    ? chosen
    : "";
  return (
    <>
      <PageHeader title="Limbah">
        <ItemPicker
          items={items}
          value={selectedItem}
          onChange={setSelectedItem}
        />
      </PageHeader>
      <div className={`band-pair waste-desk ${canWrite ? "" : "single"}`}>
        {canWrite && (
          <section className="waste-form">
            <h2>Catat pembuangan</h2>
            <form
              className="form-stack"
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
                  async () => setChosen(""),
                )
              }
            >
              <FormField label="Batch">
                <select
                  name="batch_id"
                  required
                  value={batchId}
                  onChange={(event) => setChosen(event.target.value)}
                >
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
          </section>
        )}
        <div className="waste-evidence">
          <section>
            <div className="section-head">
              <div>
                <h2>Tercatat hari ini</h2>
                <p>Hanya pembuangan yang sudah dicatat, bukan proyeksi.</p>
              </div>
            </div>
            {recorded.some(isPositive) ? (
              <RecordedWaste
                name={selected?.name ?? "bahan"}
                metrics={recorded}
              />
            ) : pageLoading ? (
              <p className="muted" role="status">
                Memuat catatan limbah…
              </p>
            ) : !asked ? null : (
              <Empty>
                {recorded.some(isKnown)
                  ? `Belum ada pembuangan ${selected?.name ?? "bahan"} yang dicatat hari ini.`
                  : "Data limbah tidak tersedia."}
              </Empty>
            )}
          </section>
          <section>
            <div className="section-head">
              <h2>Batch dengan sisa fisik</h2>
            </div>
            {physicalBatches.length ? (
              <DataTable
                caption={`Batch ${selected?.name ?? ""} dengan sisa fisik`}
                headers={[
                  "Batas pakai",
                  num("Fisik"),
                  num("Layak pakai"),
                  "Kelayakan",
                  "Batch",
                ]}
              >
                {physicalBatches.map((batch) => (
                  <tr
                    key={batch.batch_id}
                    aria-selected={canWrite && batch.batch_id === batchId}
                  >
                    <td>
                      <ShelfLife expiry={batch.expiry_on} today={todayDate} />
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
                      <Status
                        value={
                          batch.expiry_on !== null &&
                          batch.expiry_on <= todayDate
                            ? "expired"
                            : batch.eligibility
                        }
                      />
                    </td>
                    <td className="nowrap">
                      {canWrite ? (
                        <button
                          type="button"
                          className="link-button"
                          title={batch.batch_id}
                          onClick={() => setChosen(batch.batch_id)}
                        >
                          Pilih {batch.batch_id.slice(0, 8)}
                        </button>
                      ) : (
                        <code title={batch.batch_id}>
                          {batch.batch_id.slice(0, 8)}
                        </code>
                      )}
                    </td>
                  </tr>
                ))}
              </DataTable>
            ) : (
              <Empty>Tidak ada batch dengan sisa fisik untuk bahan ini.</Empty>
            )}
          </section>
        </div>
      </div>
    </>
  );
}
