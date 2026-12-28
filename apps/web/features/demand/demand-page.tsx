import { useState } from "react";
import type { DemandRecord, Page } from "@/app/lib/api";
import { request } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { DemandChart } from "@/components/shared/demand-chart";
import { Empty, FormField } from "@/components/shared/forms";
import { ItemSelect, SourceSelect } from "@/features/master-data/selectors";
import type { DemandProps } from "@/features/workspace/types";
import { formatDate, quantity } from "@/lib/format";
import { provenanceLabel, targetLabel } from "@/lib/labels";

export function DemandPage({
  base,
  canWrite,
  busy,
  pageLoading,
  sources,
  items,
  selectedItem,
  setSelectedItem,
  demand,
  from,
  to,
  setFrom,
  setTo,
  nextCursor,
  setNextCursor,
  setDemand,
  setPageError,
  importFile,
}: DemandProps) {
  const [target, setTarget] = useState("");
  const itemName =
    items.find((item) => item.item_id === selectedItem)?.name ?? "bahan";
  const targets = [...new Set(demand.map((row) => row.target_kind))].sort();
  const shownTarget = targets.includes(target) ? target : (targets[0] ?? "");
  // Sales and simulated demand are different quantities and never share a line.
  const series = demand
    .filter((row) => row.target_kind === shownTarget)
    .toSorted((a, b) => a.period.localeCompare(b.period));

  async function more() {
    if (!selectedItem || !nextCursor) return;
    setPageError("");
    try {
      const query = new URLSearchParams({
        item_id: selectedItem,
        from,
        to,
        limit: "50",
        cursor: nextCursor,
      });
      const result = await request<Page<DemandRecord>>(
        `${base}demand?${query}`,
      );
      setDemand([...demand, ...result.items]);
      setNextCursor(result.next_cursor);
    } catch (error) {
      setPageError(
        error instanceof Error ? error.message : "Riwayat gagal dimuat.",
      );
    }
  }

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
        <FormField label="Dari">
          <input
            type="date"
            value={from}
            max={to}
            onChange={(event) => setFrom(event.target.value)}
          />
        </FormField>
        <FormField label="Sampai">
          <input
            type="date"
            value={to}
            min={from}
            onChange={(event) => setTo(event.target.value)}
          />
        </FormField>
        {targets.length > 1 && (
          <FormField label="Jenis pada grafik">
            <select
              value={shownTarget}
              onChange={(event) => setTarget(event.target.value)}
            >
              {targets.map((kind) => (
                <option key={kind} value={kind}>
                  {targetLabel(kind)}
                </option>
              ))}
            </select>
          </FormField>
        )}
      </div>
      {demand.length > 0 ? (
        <div className="stack">
          <section className="block">
            <div className="section-head">
              <h2>Permintaan harian {itemName}</h2>
              <p>
                {targetLabel(shownTarget)}. Garis terputus pada tanggal tanpa
                catatan.
                {nextCursor &&
                  " Grafik baru memuat sebagian periode; muat catatan berikutnya untuk melengkapinya."}
              </p>
            </div>
            <DemandChart
              label={`${targetLabel(shownTarget)} ${itemName}, ${series.length} hari dalam ${series[0].unit}`}
              unit={series[0].unit}
              history={series.map((row) => ({
                date: row.period,
                value: row.quantity,
              }))}
            />
          </section>
          <section className="sheet">
            <div className="section-head">
              <h2>Catatan</h2>
            </div>
            <DataTable
              wide
              caption={`Catatan permintaan ${itemName}`}
              headers={[
                "Tanggal",
                num("Jumlah"),
                "Jenis",
                "Ketersediaan stok",
                "Asal data",
                "ID catatan",
              ]}
            >
              {demand.map((record) => (
                <tr key={`${record.record_id}-${record.period}`}>
                  <td className="nowrap">{formatDate(record.period)}</td>
                  <td className="num">
                    <strong>{quantity(record.quantity, record.unit)}</strong>
                  </td>
                  <td>{targetLabel(record.target_kind)}</td>
                  <td>
                    {record.availability_flag == null
                      ? "Tidak diketahui"
                      : record.availability_flag
                        ? "Tersedia"
                        : "Tidak tersedia"}
                  </td>
                  <td>{provenanceLabel(record.provenance.kind)}</td>
                  <td>
                    <code>{record.source_record_id}</code>
                  </td>
                </tr>
              ))}
            </DataTable>
            {nextCursor && (
              <>
                <button
                  className="button secondary"
                  onClick={() => void more()}
                >
                  Muat catatan berikutnya
                </button>
              </>
            )}
          </section>
        </div>
      ) : (
        !pageLoading && (
          <Empty>
            Tidak ada catatan {itemName} pada periode ini. Tanggal tanpa catatan
            tidak berarti permintaan nol.
          </Empty>
        )
      )}
      {canWrite && (
        <>
          <details className="disclosure">
            <summary>Impor riwayat dari CSV</summary>
            <form
              className="form-stack import-form"
              onSubmit={(event) => void importFile(event)}
              encType="multipart/form-data"
            >
              <FormField label="Sumber data">
                <SourceSelect sources={sources} />
              </FormField>
              <FormField
                label="Berkas CSV"
                hint="UTF-8, paling besar 1 MB dan 1.000 baris. Sel kosong ditolak, bukan dibaca sebagai nol. Jika satu baris salah, seluruh impor dibatalkan."
              >
                <input
                  name="file"
                  type="file"
                  accept=".csv,text/csv"
                  required
                />
              </FormField>
              <button
                className="button primary"
                disabled={busy || !sources.length}
              >
                {busy ? "Mengimpor…" : "Impor riwayat"}
              </button>
            </form>
          </details>
        </>
      )}
    </>
  );
}
