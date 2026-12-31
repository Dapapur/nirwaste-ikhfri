import { TruckIcon } from "@phosphor-icons/react";
import { useState } from "react";
import type { Inbound } from "@/app/lib/api";
import { ActionSheet } from "@/components/shared/action-sheet";
import { DataTable, num } from "@/components/shared/data-table";
import { Dialog } from "@/components/shared/dialog";
import { Empty, FormField, QuantityInput } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { SourceSelect, UnitSelect } from "@/features/master-data/selectors";
import type { SharedPage } from "@/features/workspace/types";
import { formatDate, newId, quantity } from "@/lib/format";

const inboundStatus = {
  pending: ["pending", "Menunggu"],
  confirmed: ["available", "Terkonfirmasi"],
  received: ["received", "Diterima"],
} as const;

export function InboundPanel({
  base,
  canWrite,
  sources,
  items,
  suppliers,
  inbounds,
  selectedItem,
  busy,
  submit,
  send,
  setPageError,
  setStatusMessage,
  refresh,
  todayDate,
}: SharedPage) {
  const [receiving, setReceiving] = useState<Inbound | null>(null);
  const [saving, setSaving] = useState(false);
  const selected = items.find((item) => item.item_id === selectedItem);

  async function receive(inbound: Inbound) {
    if (!canWrite || busy || saving) return;
    setSaving(true);
    setPageError("");
    try {
      await send(
        `${base}inbound/${inbound.inbound_id}/receive`,
        "POST",
        { event_id: newId(), expected_version: inbound.version },
        `receive-${inbound.inbound_id}`,
      );
      setStatusMessage("Barang masuk diterima dan batch persediaan dibuat.");
      await refresh();
    } catch (error) {
      setPageError(
        error instanceof Error ? error.message : "Penerimaan gagal.",
      );
    } finally {
      setSaving(false);
      setReceiving(null);
    }
  }

  return (
    <>
      <section className="band">
        <div className="section-head">
          <div>
            <h2>Barang masuk</h2>
            <p>Barang menjadi stok fisik setelah diterima.</p>
          </div>
          {canWrite && (
            <ActionSheet
              primary
              label="Catat barang masuk"
              title={`Barang masuk ${selected?.name ?? ""}`}
              icon={TruckIcon}
            >
              {(done) => (
                <form
                  className="form-stack"
                  onSubmit={(event) =>
                    void submit(
                      event,
                      "inbound",
                      `${base}inbound`,
                      "POST",
                      (data) => ({
                        item_id: selectedItem,
                        supplier_id: data.get("supplier_id") || null,
                        arrival_on: data.get("arrival_on"),
                        quantity: data.get("quantity"),
                        unit: data.get("unit"),
                        expiry_on: data.get("expiry_on") || null,
                        status: data.get("status"),
                        source_id: data.get("source_id"),
                      }),
                      "Barang masuk dicatat dan belum menjadi stok fisik.",
                      done,
                    )
                  }
                >
                  <FormField label="Pemasok">
                    <select name="supplier_id" defaultValue="">
                      <option value="">Tidak diketahui</option>
                      {suppliers.map((supplier) => (
                        <option
                          key={supplier.supplier_id}
                          value={supplier.supplier_id}
                        >
                          {supplier.name}
                          {supplier.active ? "" : " (nonaktif)"}
                        </option>
                      ))}
                    </select>
                  </FormField>
                  <FormField label="Tanggal kedatangan">
                    <input
                      key={todayDate}
                      name="arrival_on"
                      type="date"
                      required
                      defaultValue={todayDate}
                    />
                  </FormField>
                  <div className="field-pair">
                    <FormField label="Jumlah">
                      <QuantityInput name="quantity" />
                    </FormField>
                    <FormField label="Satuan">
                      <UnitSelect unit={selected?.unit} />
                    </FormField>
                  </div>
                  <FormField
                    label="Hari pertama tidak dapat dipakai"
                    hint="Kosongkan jika tidak diketahui."
                  >
                    <input name="expiry_on" type="date" />
                  </FormField>
                  <FormField label="Status">
                    <select name="status">
                      <option value="confirmed">Terkonfirmasi</option>
                      <option value="pending">Menunggu</option>
                    </select>
                  </FormField>
                  <FormField label="Sumber data">
                    <SourceSelect sources={sources} />
                  </FormField>
                  <button
                    className="button primary"
                    disabled={busy || !selectedItem}
                  >
                    {busy ? "Menyimpan…" : "Simpan barang masuk"}
                  </button>
                </form>
              )}
            </ActionSheet>
          )}
        </div>
        {inbounds.length ? (
          <DataTable
            wide
            caption={`Barang masuk ${selected?.name ?? ""}`}
            headers={[
              "Tiba",
              num("Jumlah"),
              "Pemasok",
              "Status",
              "Batas pakai",
              "Tindakan",
            ]}
          >
            {inbounds.map((inbound) => (
              <tr key={inbound.inbound_id}>
                <td className="nowrap">{formatDate(inbound.arrival_on)}</td>
                <td className="num">
                  <strong>{quantity(inbound.quantity, inbound.unit)}</strong>
                </td>
                <td>
                  {suppliers.find(
                    (supplier) => supplier.supplier_id === inbound.supplier_id,
                  )?.name ?? "Tidak diketahui"}
                </td>
                <td>
                  <Status
                    value={inboundStatus[inbound.status][0]}
                    label={inboundStatus[inbound.status][1]}
                  />
                </td>
                <td className="nowrap">
                  {inbound.expiry_on
                    ? formatDate(inbound.expiry_on)
                    : "Tidak diketahui"}
                </td>
                <td>
                  {inbound.status === "received" ? (
                    "Batch dibuat"
                  ) : inbound.status === "pending" ? (
                    "Belum terkonfirmasi"
                  ) : canWrite ? (
                    <button
                      className="button secondary"
                      disabled={busy || saving}
                      onClick={() => setReceiving(inbound)}
                    >
                      Terima
                    </button>
                  ) : (
                    "Menunggu penerimaan"
                  )}
                </td>
              </tr>
            ))}
          </DataTable>
        ) : (
          <Empty>Belum ada barang masuk untuk bahan ini.</Empty>
        )}
      </section>
      <Dialog
        open={receiving !== null}
        title="Terima barang ini?"
        onClose={() => setReceiving(null)}
      >
        {receiving && (
          <div className="form-stack">
            <p>
              {quantity(receiving.quantity, receiving.unit)} {selected?.name}{" "}
              akan menambah stok fisik sebagai batch baru.
            </p>
            <div className="actions">
              <button
                className="button secondary"
                disabled={saving}
                onClick={() => setReceiving(null)}
              >
                Batal
              </button>
              <button
                className="button primary"
                disabled={saving}
                onClick={() => void receive(receiving)}
              >
                {saving ? "Menyimpan…" : "Terima barang"}
              </button>
            </div>
          </div>
        )}
      </Dialog>
    </>
  );
}
