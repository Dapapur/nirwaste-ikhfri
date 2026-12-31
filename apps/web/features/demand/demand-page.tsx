import { useState } from "react";
import type { DemandRecord, Page } from "@/app/lib/api";
import { request } from "@/app/lib/api";
import { PageHeader } from "@/components/layout/page-header";
import { DataTable, num } from "@/components/shared/data-table";
import { ColumnChart } from "@/components/charts/column-chart";
import { WeekHeatmap } from "@/components/charts/week-heatmap";
import { Empty, FormField } from "@/components/shared/forms";
import { ItemPicker, SourceSelect } from "@/features/master-data/selectors";
import type { DemandProps } from "@/features/workspace/types";
import { formatDate, quantity } from "@/lib/format";
import { provenanceLabel, targetLabel } from "@/lib/labels";

// Mirrors the columns the import endpoint requires.
const CSV_COLUMNS = [
  "record_id",
  "item_id",
  "period",
  "quantity",
  "unit",
  "target_kind",
  "availability_flag",
  "source_id",
];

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
  // The day read in one chart is marked in the other.
  const [day, setDay] = useState<string | null>(null);
  const itemName =
    items.find((item) => item.item_id === selectedItem)?.name ?? "bahan";
  const targets = [...new Set(demand.map((row) => row.target_kind))].sort();
  const shownTarget = targets.includes(target) ? target : (targets[0] ?? "");
  // Sales and simulated demand are different quantities and never share a chart.
  const series = demand
    .filter((row) => row.target_kind === shownTarget)
    .toSorted((a, b) => a.period.localeCompare(b.period));

  const records = series.map((row) => ({
    date: row.period,
    value: row.quantity,
    source: provenanceLabel(row.provenance.kind),
  }));
  const days = demand.map((row) => row.period).toSorted();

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
      <PageHeader title="Permintaan">
        <ItemPicker
          items={items}
          value={selectedItem}
          onChange={setSelectedItem}
        />
        <div className="toolbar">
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
      </PageHeader>
      {demand.length > 0 && (
        <section className="band">
          <div className="series-head">
            <div>
              <h2>Permintaan harian {itemName}</h2>
              <p className="muted small">
                Satu kolom per hari. Tanggal tanpa catatan bukan nol.
                {nextCursor &&
                  " Grafik baru memuat sebagian periode; muat catatan berikutnya untuk melengkapinya."}
              </p>
            </div>
            <dl className="facts">
              <div>
                <dt>Catatan dimuat</dt>
                <dd>
                  {demand.length}
                  {nextCursor && ", masih ada berikutnya"}
                </dd>
              </div>
              <div>
                <dt>Cakupan catatan dimuat</dt>
                <dd>
                  {formatDate(days[0])} sampai{" "}
                  {formatDate(days[days.length - 1])}
                </dd>
              </div>
              <div>
                <dt>Jenis</dt>
                <dd>{targetLabel(shownTarget)}</dd>
              </div>
            </dl>
          </div>
          <div className="series">
            <ColumnChart
              key={`columns-${selectedItem}-${shownTarget}`}
              label={`${targetLabel(shownTarget)} ${itemName} per hari dalam ${series[0].unit}`}
              unit={series[0].unit}
              height={320}
              records={records}
              marked={day}
              onInspect={setDay}
            />
            <section>
              <h3>Pola mingguan</h3>
              <WeekHeatmap
                key={`weeks-${selectedItem}-${shownTarget}`}
                label={`Pola mingguan ${itemName} dalam ${series[0].unit}`}
                records={records}
                unit={series[0].unit}
                marked={day}
                onInspect={setDay}
              />
            </section>
          </div>
        </section>
      )}
      <div className={`band-pair records ${canWrite ? "" : "single"}`}>
        <section>
          <div className="section-head">
            <h2>Catatan</h2>
          </div>
          {demand.length > 0 ? (
            <>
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
                <button
                  className="button secondary"
                  onClick={() => void more()}
                >
                  Muat catatan berikutnya
                </button>
              )}
            </>
          ) : (
            !pageLoading && (
              <Empty>
                Tidak ada catatan {itemName} pada periode ini. Tanggal tanpa
                catatan tidak berarti permintaan nol.
              </Empty>
            )
          )}
        </section>
        {canWrite && (
          <aside className="import-desk">
            <h2>Impor riwayat dari CSV</h2>
            <form
              className="form-stack"
              onSubmit={(event) => void importFile(event)}
              encType="multipart/form-data"
            >
              <FormField label="Sumber data">
                <SourceSelect sources={sources} />
              </FormField>
              <FormField
                label="Berkas CSV"
                hint="UTF-8, paling besar 1 MB dan 1.000 baris."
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
              <div className="requirements">
                <h3>Kolom wajib</h3>
                <ul className="columns">
                  {CSV_COLUMNS.map((column) => (
                    <li key={column}>
                      <code>{column}</code>
                    </li>
                  ))}
                </ul>
                <p style={{ marginTop: 12 }}>
                  <code>item_id</code> berisi ID eksternal bahan pada sumber
                  data yang dipilih. Sel jumlah yang kosong ditolak, bukan
                  dibaca sebagai nol. Jika satu baris salah, seluruh impor
                  dibatalkan.
                </p>
              </div>
            </form>
          </aside>
        )}
      </div>
    </>
  );
}
