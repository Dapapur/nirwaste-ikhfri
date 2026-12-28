import { useState } from "react";
import type { FormEvent } from "react";
import type { Source, Supplier, SupplierTerm } from "@/app/lib/api";
import type { SharedPage } from "@/features/workspace/types";
import { Dialog } from "@/components/shared/dialog";
import { ErrorNotice } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";

export function SupplierTermEditor({
  term,
  unit = "satuan",
  base,
  suppliers,
  sources,
  canWrite,
  busy,
  itemHasOtherActiveTerm,
  send,
  setPageError,
  setStatusMessage,
  refresh,
}: {
  term: SupplierTerm;
  unit?: string;
  base: string;
  suppliers: Supplier[];
  sources: Source[];
  canWrite: boolean;
  busy: boolean;
  itemHasOtherActiveTerm: boolean;
  send: SharedPage["send"];
  setPageError: (value: string) => void;
  setStatusMessage: (value: string) => void;
  refresh: () => Promise<void>;
}) {
  const [editing, setEditing] = useState(false);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  async function update(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canWrite || busy || saving) return;
    const data = new FormData(event.currentTarget);
    const active = data.get("active") === "true";
    const supplier = suppliers.find(
      (candidate) => candidate.supplier_id === data.get("supplier_id"),
    );
    if (active && (!supplier?.active || itemHasOtherActiveTerm)) {
      setError(
        "Syarat aktif memerlukan pemasok aktif dan tidak boleh menduplikasi syarat aktif bahan ini.",
      );
      return;
    }
    setPageError("");
    setError("");
    setSaving(true);
    try {
      await send(
        `${base}supplier-terms/${term.term_id}`,
        "PUT",
        {
          item_id: term.item_id,
          supplier_id: data.get("supplier_id"),
          lead_days: Number(data.get("lead_days")),
          pack_qty: data.get("pack_qty"),
          min_order_qty: data.get("min_order_qty"),
          shelf_life_days: Number(data.get("shelf_life_days")),
          unit_cost: Number(data.get("unit_cost")),
          source_id: data.get("source_id"),
          active,
          version: term.version,
        },
        `supplier-term-${term.term_id}`,
      );
      setStatusMessage("Syarat pemasok diperbarui.");
      setEditing(false);
      await refresh();
    } catch (cause) {
      setError(
        cause instanceof Error
          ? cause.message
          : "Syarat pemasok gagal diperbarui.",
      );
    } finally {
      setSaving(false);
    }
  }
  const close = () => {
    setEditing(false);
    setError("");
  };
  return (
    <>
      <button
        className="button secondary"
        disabled={!canWrite || busy}
        onClick={() => setEditing(true)}
      >
        Ubah
      </button>
      <Dialog open={editing} title="Ubah syarat pemasok" onClose={close}>
        <form className="form-stack" onSubmit={(event) => void update(event)}>
          <label className="field">
            <span>Pemasok</span>
            <select name="supplier_id" defaultValue={term.supplier_id} required>
              {suppliers.map((supplier) => (
                <option key={supplier.supplier_id} value={supplier.supplier_id}>
                  {supplier.name}
                  {supplier.active ? "" : " (nonaktif)"}
                </option>
              ))}
            </select>
          </label>
          <div className="field-pair">
            <label className="field">
              <span>Waktu tunggu (hari)</span>
              <input
                name="lead_days"
                type="number"
                min="0"
                step="1"
                defaultValue={term.lead_days}
                required
              />
            </label>
            <label className="field">
              <span>Kemasan</span>
              <input
                name="pack_qty"
                inputMode="decimal"
                min="0.001"
                step="0.001"
                defaultValue={term.pack_qty}
                required
              />
            </label>
            <label className="field">
              <span>Minimum</span>
              <input
                name="min_order_qty"
                inputMode="decimal"
                min="0"
                step="0.001"
                defaultValue={term.min_order_qty}
                required
              />
            </label>
            <label className="field">
              <span>Masa simpan (hari)</span>
              <input
                name="shelf_life_days"
                type="number"
                min="1"
                step="1"
                defaultValue={term.shelf_life_days}
                required
              />
            </label>
            <label className="field">
              <span>Harga per {unit} (IDR)</span>
              <input
                name="unit_cost"
                type="number"
                min="0"
                step="1"
                defaultValue={term.unit_cost}
                required
              />
            </label>
            <label className="field">
              <span>Status</span>
              <select
                name="active"
                defaultValue={term.active ? "true" : "false"}
              >
                <option value="true">Aktif</option>
                <option value="false">Nonaktif</option>
              </select>
            </label>
          </div>
          <label className="field">
            <span>Sumber data</span>
            <select name="source_id" defaultValue={term.source_id}>
              {sources.map((source) => (
                <option key={source.source_id} value={source.source_id}>
                  {source.origin || source.generator_run_id}
                </option>
              ))}
            </select>
          </label>

          <ErrorNotice error={error} />
          <div className="actions">
            <button type="button" className="button secondary" onClick={close}>
              Batal
            </button>
            <button className="button primary" disabled={saving}>
              {saving ? "Menyimpan…" : "Simpan syarat"}
            </button>
          </div>
        </form>
      </Dialog>
    </>
  );
}

export function SupplierRow({
  supplier,
  base,
  canWrite,
  busy,
  send,
  setPageError,
  setStatusMessage,
  refresh,
}: {
  supplier: Supplier;
  base: string;
  canWrite: boolean;
  busy: boolean;
  send: SharedPage["send"];
  setPageError: (value: string) => void;
  setStatusMessage: (value: string) => void;
  refresh: () => Promise<void>;
}) {
  const [name, setName] = useState(supplier.name);
  async function save(active?: boolean) {
    if (!canWrite || busy) return;
    setPageError("");
    try {
      await send(
        `${base}suppliers/${supplier.supplier_id}`,
        "PATCH",
        active === undefined ? { name } : { active },
        `supplier-${supplier.supplier_id}`,
      );
      setStatusMessage(
        active === false
          ? "Pemasok dan syarat aktif dinonaktifkan."
          : "Pemasok diperbarui.",
      );
      await refresh();
    } catch (error) {
      setPageError(error instanceof Error ? error.message : "Pembaruan gagal.");
    }
  }
  return (
    <tr>
      <th scope="row">{supplier.code}</th>
      <td>
        {canWrite ? (
          <div className="name-edit">
            <input
              aria-label={`Nama pemasok ${supplier.code}`}
              value={name}
              onChange={(event) => setName(event.target.value)}
              maxLength={200}
            />
            {name !== supplier.name && (
              <button
                className="button secondary"
                disabled={busy || !name.trim()}
                onClick={() => void save()}
              >
                Simpan
              </button>
            )}
          </div>
        ) : (
          supplier.name
        )}
      </td>
      <td>
        <Status
          value={supplier.active ? "active" : "inactive"}
          label={supplier.active ? "Aktif" : "Nonaktif"}
        />
      </td>
      {canWrite && (
        <td>
          <button
            className={`button ${supplier.active ? "destructive" : "secondary"}`}
            disabled={busy}
            onClick={() => void save(!supplier.active)}
          >
            {supplier.active ? "Nonaktifkan" : "Aktifkan"}
          </button>
        </td>
      )}
    </tr>
  );
}
