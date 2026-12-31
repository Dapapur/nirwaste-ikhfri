import { TruckIcon } from "@phosphor-icons/react";
import { ActionSheet } from "@/components/shared/action-sheet";
import { DataTable } from "@/components/shared/data-table";
import { Empty, FormField } from "@/components/shared/forms";
import { SupplierRow } from "@/features/suppliers/supplier-management";
import type { SharedPage } from "@/features/workspace/types";

export function SuppliersSection({
  base,
  canWrite,
  suppliers,
  busy,
  submit,
  send,
  setPageError,
  setStatusMessage,
  refresh,
}: SharedPage) {
  return (
    <>
      <section>
        <div className="section-head">
          <div>
            <h2>Pemasok</h2>
            <p>
              Kode tidak dapat diubah. Menonaktifkan pemasok juga menonaktifkan
              syarat aktifnya.
            </p>
          </div>
          {canWrite && (
            <ActionSheet primary label="Tambah pemasok" icon={TruckIcon}>
              {(done) => (
                <form
                  className="form-stack"
                  onSubmit={(event) =>
                    void submit(
                      event,
                      "supplier",
                      `${base}suppliers`,
                      "POST",
                      (data) => ({
                        code: data.get("code"),
                        name: data.get("name"),
                        active: true,
                      }),
                      "Pemasok tercatat.",
                      done,
                    )
                  }
                >
                  <FormField label="Kode pemasok">
                    <input name="code" required maxLength={100} />
                  </FormField>
                  <FormField label="Nama pemasok">
                    <input name="name" required maxLength={200} />
                  </FormField>
                  <button className="button primary" disabled={busy}>
                    Tambah pemasok
                  </button>
                </form>
              )}
            </ActionSheet>
          )}
        </div>
        {suppliers.length ? (
          <DataTable
            wide={canWrite}
            caption="Pemasok"
            headers={
              canWrite
                ? ["Kode", "Nama", "Status", "Tindakan"]
                : ["Kode", "Nama", "Status"]
            }
          >
            {suppliers.map((supplier) => (
              <SupplierRow
                key={supplier.supplier_id}
                {...{
                  supplier,
                  base,
                  canWrite,
                  busy,
                  send,
                  setPageError,
                  setStatusMessage,
                  refresh,
                }}
              />
            ))}
          </DataTable>
        ) : (
          <Empty>Belum ada pemasok.</Empty>
        )}
      </section>
    </>
  );
}
