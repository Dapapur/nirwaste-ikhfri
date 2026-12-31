import { ArrowsDownUpIcon, PlusIcon } from "@phosphor-icons/react";
import { useState } from "react";
import { ActionSheet } from "@/components/shared/action-sheet";
import { DataTable, num } from "@/components/shared/data-table";
import { Empty, FormField, QuantityInput } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { ShelfLife } from "@/components/shared/stock";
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
  selectedItem,
  busy,
  submit,
  todayDate,
}: SharedPage) {
  const [batchStatus, setBatchStatus] = useState("all");
  const selected = items.find((item) => item.item_id === selectedItem);
  const visible = batches.filter(
    (batch) =>
      batchStatus === "all" ||
      (batchStatus === "expired"
        ? batch.expiry_on !== null && batch.expiry_on <= todayDate
        : batch.eligibility === batchStatus),
  );

  return (
    <section className="band">
      <div className="section-head">
        <div>
          <h2>Batch</h2>
          <p>Urutan pemakaian mengikuti batas pakai terdekat (FEFO).</p>
        </div>
        <div className="toolbar">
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
          {canWrite && (
            <>
              <ActionSheet
                label="Tambah batch"
                title={`Batch baru ${selected?.name ?? ""}`}
                icon={PlusIcon}
              >
                {(done) => (
                  <form
                    className="form-stack"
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
                        done,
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
              </ActionSheet>
              <ActionSheet
                primary
                label="Catat pergerakan"
                title={`Pergerakan ${selected?.name ?? ""}`}
                icon={ArrowsDownUpIcon}
              >
                {(done) => (
                  <form
                    className="form-stack"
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
                        done,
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
                        <option value="adjustment_out">
                          Penyesuaian keluar
                        </option>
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
                )}
              </ActionSheet>
            </>
          )}
        </div>
      </div>
      {visible.length ? (
        <DataTable
          wide
          caption={`Batch ${selected?.name ?? ""}`}
          headers={[
            "Batas pakai",
            num("Layak pakai"),
            num("Fisik"),
            "Kelayakan",
            "Diterima",
            "Asal data",
          ]}
        >
          {visible.map((batch) => (
            <tr key={batch.batch_id}>
              <td>
                <ShelfLife expiry={batch.expiry_on} today={todayDate} />
              </td>
              <td className="num">
                <strong>{quantity(batch.usable_qty, batch.unit)}</strong>
              </td>
              <td className="num">
                {quantity(batch.physical_qty, batch.unit)}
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
              <td className="nowrap">{formatDate(batch.received_on)}</td>
              <td>
                {provenanceLabel(
                  sources.find((source) => source.source_id === batch.source_id)
                    ?.kind,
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
  );
}
