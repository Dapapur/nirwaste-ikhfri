import { PlusIcon } from "@phosphor-icons/react";
import { ActionSheet } from "@/components/shared/action-sheet";
import { DataTable, num } from "@/components/shared/data-table";
import { Empty, FormField, QuantityInput } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { SourceSelect } from "@/features/master-data/selectors";
import { SupplierTermEditor } from "@/features/suppliers/supplier-management";
import type { SharedPage } from "@/features/workspace/types";
import { money, quantity } from "@/lib/format";

export function TermsSection({
  base,
  canWrite,
  items,
  sources,
  suppliers,
  terms,
  selectedItem,
  busy,
  submit,
  send,
  setPageError,
  setStatusMessage,
  refresh,
}: SharedPage) {
  const selected = items.find((item) => item.item_id === selectedItem);
  const itemTerms = terms.filter((term) => term.item_id === selectedItem);
  const activeTerms = itemTerms.filter((term) => term.active);
  return (
    <>
      <section>
        <div className="section-head">
          <div>
            <h2>Syarat pemasok untuk {selected?.name ?? "bahan"}</h2>
            <p>
              Satu bahan hanya dapat memiliki satu syarat aktif.
              {canWrite &&
                activeTerms.length > 0 &&
                " Ubah atau nonaktifkan syarat ini sebelum menambah yang baru."}
            </p>
          </div>
          {canWrite && !activeTerms.length && (
            <ActionSheet
              primary
              label="Tambah syarat"
              title="Syarat pemasok baru"
              icon={PlusIcon}
            >
              {(done) => (
                <form
                  className="form-stack"
                  onSubmit={(event) =>
                    void submit(
                      event,
                      "supplier-term",
                      `${base}supplier-terms`,
                      "POST",
                      (data) => ({
                        item_id: selectedItem,
                        supplier_id: data.get("supplier_id"),
                        lead_days: Number(data.get("lead_days")),
                        pack_qty: data.get("pack_qty"),
                        min_order_qty: data.get("min_order_qty"),
                        shelf_life_days: Number(data.get("shelf_life_days")),
                        unit_cost: Number(data.get("unit_cost")),
                        source_id: data.get("source_id"),
                      }),
                      "Syarat pemasok tercatat.",
                      done,
                    )
                  }
                >
                  <FormField label="Pemasok">
                    <select name="supplier_id" required defaultValue="">
                      <option value="" disabled>
                        Pilih pemasok
                      </option>
                      {suppliers
                        .filter((supplier) => supplier.active)
                        .map((supplier) => (
                          <option
                            key={supplier.supplier_id}
                            value={supplier.supplier_id}
                          >
                            {supplier.name}
                          </option>
                        ))}
                    </select>
                  </FormField>
                  <FormField label="Waktu tunggu (hari)">
                    <input
                      name="lead_days"
                      type="number"
                      min="0"
                      step="1"
                      required
                    />
                  </FormField>
                  <FormField label="Ukuran kemasan">
                    <QuantityInput name="pack_qty" />
                  </FormField>
                  <FormField label="Minimum pemesanan">
                    <QuantityInput name="min_order_qty" />
                  </FormField>
                  <FormField label="Masa simpan (hari)">
                    <input
                      name="shelf_life_days"
                      type="number"
                      min="1"
                      step="1"
                      required
                    />
                  </FormField>
                  <FormField
                    label={`Harga per ${selected?.unit ?? "satuan"} (IDR)`}
                  >
                    <input
                      name="unit_cost"
                      type="number"
                      min="0"
                      step="1"
                      required
                    />
                  </FormField>
                  <FormField label="Sumber data">
                    <SourceSelect sources={sources} />
                  </FormField>
                  <button
                    className="button primary"
                    disabled={busy || !selectedItem || activeTerms.length > 0}
                  >
                    Tambah syarat
                  </button>
                </form>
              )}
            </ActionSheet>
          )}
        </div>
        {itemTerms.length ? (
          <DataTable
            wide
            caption={`Syarat pemasok ${selected?.name ?? ""}`}
            headers={[
              "Pemasok",
              num(`Harga per ${selected?.unit ?? "satuan"}`),
              num("Kemasan"),
              num("Minimum"),
              num("Waktu tunggu"),
              num("Masa simpan"),
              "Status",
              ...(canWrite ? ["Tindakan"] : []),
            ]}
          >
            {itemTerms.map((term) => (
              <tr key={term.term_id}>
                <th scope="row">
                  {suppliers.find(
                    (supplier) => supplier.supplier_id === term.supplier_id,
                  )?.name ?? "Tidak tersedia"}
                </th>
                <td className="num">{money(term.unit_cost)}</td>
                <td className="num">
                  {quantity(term.pack_qty, selected?.unit)}
                </td>
                <td className="num">
                  {quantity(term.min_order_qty, selected?.unit)}
                </td>
                <td className="num">{term.lead_days} hari</td>
                <td className="num">{term.shelf_life_days} hari</td>
                <td>
                  <Status
                    value={term.active ? "active" : "inactive"}
                    label={term.active ? "Aktif" : "Nonaktif"}
                  />
                </td>
                {canWrite && (
                  <td>
                    <SupplierTermEditor
                      {...{
                        term,
                        unit: selected?.unit,
                        base,
                        suppliers,
                        sources,
                        canWrite,
                        busy,
                        itemHasOtherActiveTerm: term.active
                          ? false
                          : activeTerms.length > 0,
                        send,
                        setPageError,
                        setStatusMessage,
                        refresh,
                      }}
                    />
                  </td>
                )}
              </tr>
            ))}
          </DataTable>
        ) : (
          <Empty>
            Belum ada syarat pemasok. Bahan tanpa syarat aktif tidak dapat
            diusulkan dalam rencana pengadaan.
          </Empty>
        )}
      </section>
    </>
  );
}
