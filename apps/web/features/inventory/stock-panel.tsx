import { useState } from "react";
import { DataTable, num } from "@/components/shared/data-table";
import {
  Empty,
  FormField,
  QuantityInput,
  Segmented,
} from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { ShelfLife, StockBar } from "@/components/shared/stock";
import { SourceSelect, UnitSelect } from "@/features/master-data/selectors";
import type { SharedPage } from "@/features/workspace/types";
import { formatDate, newId, quantity } from "@/lib/format";
import { provenanceLabel } from "@/lib/labels";

export function StockPanel({
  base,
  canWrite,
  sources,
  items,
  batches,
  metrics,
  selectedItem,
  busy,
  submit,
  refresh,
  todayDate,
}: SharedPage) {
  const [batchStatus, setBatchStatus] = useState("all");
  const [entry, setEntry] = useState<"movement" | "batch">("movement");
  const selected = items.find((item) => item.item_id === selectedItem);
  const metric = (name: string) =>
    metrics.find((row) => row.name === name && row.item_id === selectedItem);
  const physical = metric("inventory.physical");
  const usable = metric("inventory.usable");
  const visible = batches.filter(
    (batch) =>
      batchStatus === "all" ||
      (batchStatus === "expired"
        ? batch.expiry_on !== null && batch.expiry_on <= todayDate
        : batch.eligibility === batchStatus),
  );

  return (
    <div className={`workspace ${canWrite ? "" : "single"}`}>
      <div>
        <section
          className="stock-summary"
          aria-label={`Saldo ${selected?.name ?? "bahan"}`}
        >
          <div>
            <div>
              <p>Layak pakai</p>
              <span className="figure">
                {quantity(usable?.value, usable?.unit ?? selected?.unit)}
              </span>
            </div>
            <div>
              <p>Fisik, termasuk yang tidak layak pakai</p>
              <span className="figure muted">
                {quantity(physical?.value, physical?.unit ?? selected?.unit)}
              </span>
            </div>
          </div>
          <StockBar
            physical={physical?.value}
            usable={usable?.value}
            scale={Number(physical?.value ?? 0)}
          />
          <div className="legend">
            <span>
              <i className="key-solid" /> Layak pakai
            </span>
            <span>
              <i className="key-hatch" /> Ada, tetapi tidak layak pakai
            </span>
          </div>
        </section>
        <section className="sheet">
          <div className="section-head">
            <div>
              <h2>Batch</h2>
              <p>Urutan pemakaian mengikuti batas pakai terdekat (FEFO).</p>
            </div>
            <FormField label="Tampilkan">
              <select
                value={batchStatus}
                onChange={(event) => setBatchStatus(event.target.value)}
              >
                <option value="all">Semua status</option>
                <option value="eligible">Layak</option>
                <option value="blocked">Diblokir</option>
                <option value="unknown">Tidak diketahui</option>
                <option value="expired">Kedaluwarsa</option>
              </select>
            </FormField>
          </div>
          {visible.length ? (
            <DataTable
              wide
              caption={`Batch ${selected?.name ?? ""}`}
              headers={[
                "Batas pakai",
                "Kelayakan",
                num("Layak pakai"),
                num("Fisik"),
                "Diterima",
                "Asal data",
              ]}
            >
              {visible.map((batch) => (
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
                        batch.expiry_on !== null && batch.expiry_on <= todayDate
                          ? "expired"
                          : batch.eligibility
                      }
                    />
                  </td>
                  <td className="num">
                    <strong>{quantity(batch.usable_qty, batch.unit)}</strong>
                  </td>
                  <td className="num">
                    {quantity(batch.physical_qty, batch.unit)}
                  </td>
                  <td className="nowrap">{formatDate(batch.received_on)}</td>
                  <td>
                    {provenanceLabel(
                      sources.find(
                        (source) => source.source_id === batch.source_id,
                      )?.kind,
                    )}
                  </td>
                </tr>
              ))}
            </DataTable>
          ) : (
            <Empty>
              {!items.length
                ? "Belum ada bahan. Buka Data master untuk menambahkan bahan pertama."
                : batches.length
                  ? "Tidak ada batch dengan status ini."
                  : "Belum ada batch untuk bahan ini."}
            </Empty>
          )}
        </section>
      </div>
      {canWrite && (
        <aside className="sheet" aria-label="Pencatatan persediaan">
          <Segmented
            legend="Yang dicatat"
            hideLegend
            name="stock-entry"
            value={entry}
            onChange={setEntry}
            options={[
              ["movement", "Pergerakan"],
              ["batch", "Batch baru"],
            ]}
          />
          {entry === "movement" ? (
            <form
              className="form-stack entry-form"
              onSubmit={(event) =>
                void submit(
                  event,
                  "movement",
                  `${base}inventory/movements`,
                  "POST",
                  (data) => ({
                    event_id: newId(),
                    batch_id: data.get("batch_id"),
                    kind: data.get("kind"),
                    quantity: data.get("quantity"),
                    unit: data.get("unit"),
                    occurred_at: new Date().toISOString(),
                    source_id: data.get("source_id"),
                  }),
                  "Pergerakan tercatat.",
                  refresh,
                )
              }
            >
              <FormField label="Batch">
                <select name="batch_id" required defaultValue="">
                  <option value="" disabled>
                    Pilih batch
                  </option>
                  {batches.map((batch) => (
                    <option key={batch.batch_id} value={batch.batch_id}>
                      Diterima {formatDate(batch.received_on)}, fisik{" "}
                      {quantity(batch.physical_qty, batch.unit)}
                    </option>
                  ))}
                </select>
              </FormField>
              <FormField label="Jenis pergerakan">
                <select name="kind">
                  <option value="consumption">Pemakaian</option>
                  <option value="adjustment_in">Penyesuaian masuk</option>
                  <option value="adjustment_out">Penyesuaian keluar</option>
                </select>
              </FormField>
              <div className="field-pair">
                <FormField label="Jumlah">
                  <QuantityInput name="quantity" />
                </FormField>
                <FormField label="Satuan">
                  <UnitSelect unit={selected?.unit} />
                </FormField>
              </div>
              <FormField label="Sumber data">
                <SourceSelect sources={sources} />
              </FormField>
              <button
                className="button primary"
                disabled={busy || !batches.length}
              >
                {busy ? "Menyimpan…" : "Simpan pergerakan"}
              </button>
            </form>
          ) : (
            <form
              className="form-stack entry-form"
              onSubmit={(event) =>
                void submit(
                  event,
                  "batch",
                  `${base}inventory/batches`,
                  "POST",
                  (data) => ({
                    item_id: selectedItem,
                    received_on: data.get("received_on"),
                    expiry_on: data.get("expiry_on") || null,
                    eligibility: data.get("eligibility"),
                    received_qty: data.get("received_qty"),
                    unit: data.get("unit"),
                    source_id: data.get("source_id"),
                  }),
                  "Batch tercatat.",
                  refresh,
                )
              }
            >
              <FormField label="Tanggal diterima">
                <input
                  key={todayDate}
                  name="received_on"
                  type="date"
                  required
                  defaultValue={todayDate}
                />
              </FormField>
              <FormField
                label="Hari pertama tidak dapat dipakai"
                hint="Kosongkan jika tidak diketahui."
              >
                <input name="expiry_on" type="date" />
              </FormField>
              <FormField label="Kelayakan">
                <select name="eligibility">
                  <option value="eligible">Layak</option>
                  <option value="blocked">Diblokir</option>
                  <option value="unknown">Tidak diketahui</option>
                </select>
              </FormField>
              <div className="field-pair">
                <FormField label="Jumlah diterima">
                  <QuantityInput name="received_qty" />
                </FormField>
                <FormField label="Satuan">
                  <UnitSelect unit={selected?.unit} />
                </FormField>
              </div>
              <FormField label="Sumber data">
                <SourceSelect sources={sources} />
              </FormField>
              <button
                className="button primary"
                disabled={busy || !selectedItem}
              >
                {busy ? "Menyimpan…" : "Tambah batch"}
              </button>
            </form>
          )}
        </aside>
      )}
    </div>
  );
}
