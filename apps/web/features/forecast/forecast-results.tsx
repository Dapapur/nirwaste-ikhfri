import { useState } from "react";
import type { DemandRecord, Item } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { DemandChart } from "@/components/shared/demand-chart";
import { EvidenceRefs, Notes } from "@/components/shared/evidence";
import { Empty } from "@/components/shared/forms";
import type { ActualWaste, Forecast, Risk } from "@/features/analysis/types";
import { ItemRisk } from "@/features/forecast/item-risk";
import { formatDate, quantity } from "@/lib/format";
import {
  modelLabel,
  noteLabel,
  provenanceLabel,
  targetLabel,
  wasteSourceLabel,
} from "@/lib/labels";

const CHART_DAYS = 56;

export function ForecastResults({
  forecast,
  risk,
  historical,
  actualWaste,
  items,
}: {
  forecast: Forecast | null;
  risk: Risk | null;
  historical: DemandRecord[];
  actualWaste: ActualWaste;
  items: Item[];
}) {
  const itemIds = (risk ?? forecast)!.items.map((row) => row.item_id);
  // Open on the ingredient with the largest projected loss.
  const [itemId, setItemId] = useState(
    () =>
      risk?.items.toSorted(
        (a, b) =>
          Number(b.projected_expired_qty ?? 0) -
          Number(a.projected_expired_qty ?? 0),
      )[0]?.item_id ?? itemIds[0],
  );
  const itemName = (id: string) =>
    items.find((item) => item.item_id === id)?.name ?? id;
  const itemRisk = risk?.items.find((row) => row.item_id === itemId);
  const prediction = forecast?.items.find((row) => row.item_id === itemId);
  const points = prediction?.points ?? [];
  const target = prediction?.target_kind;
  const history = historical.filter(
    (row) => row.item_id === itemId && (!target || row.target_kind === target),
  );
  const unit = prediction?.unit ?? itemRisk?.unit ?? "";
  // Forecast notes arrive as "<item id>: <reason>".
  const readNote = (note: string) => {
    const [id, ...rest] = note.split(": ");
    return rest.length && items.some((item) => item.item_id === id)
      ? `${itemName(id)}: ${noteLabel(rest.join(": "))}`
      : noteLabel(note);
  };
  const reference = (forecast ?? risk)!;

  return (
    <>
      <dl className="facts">
        <div>
          <dt>Batas riwayat</dt>
          <dd>{formatDate(reference.cutoff)}</dd>
        </div>
        <div>
          <dt>Rentang</dt>
          <dd>{reference.horizon_days} hari</dd>
        </div>
        {forecast && (
          <>
            <div>
              <dt>Model</dt>
              <dd>{modelLabel(forecast)}</dd>
            </div>
            <div>
              <dt>Asal riwayat</dt>
              <dd>
                {[
                  ...new Set(
                    forecast.input_provenance.map((source) =>
                      provenanceLabel(source.kind),
                    ),
                  ),
                ].join(", ") || "Tidak tersedia"}
              </dd>
            </div>
          </>
        )}
      </dl>
      <div className="analysis-split">
        <div className="picker" role="group" aria-label="Pilih bahan">
          {itemIds.map((id) => {
            const row = risk?.items.find((entry) => entry.item_id === id);
            const expired = Number(row?.projected_expired_qty ?? 0) > 0;
            return (
              <button
                key={id}
                type="button"
                aria-pressed={id === itemId}
                onClick={() => setItemId(id)}
              >
                <strong>{itemName(id)}</strong>
                <span className={expired ? "risk-text" : undefined}>
                  {row
                    ? quantity(row.projected_expired_qty, row.unit)
                    : "Tidak tersedia"}
                </span>
                <small>
                  Proyeksi kedaluwarsa. Tak terpenuhi:{" "}
                  {row ? quantity(row.unmet_qty, row.unit) : "tidak tersedia"}
                </small>
              </button>
            );
          })}
        </div>
        <div className="stack">
          <section className="block">
            <div className="section-head">
              <h2>Permintaan {itemName(itemId)}</h2>
              <p>
                {target && `${targetLabel(target)}. `}
                Grafik menampilkan {CHART_DAYS} hari riwayat terakhir; tabel di
                bawahnya memuat hingga 180 hari.
              </p>
            </div>
            {history.length || points.length ? (
              <DemandChart
                label={`Permintaan harian ${itemName(itemId)} dalam ${unit}: riwayat terakhir dan ${points.length} hari prediksi`}
                unit={unit}
                history={history.slice(-CHART_DAYS).map((row) => ({
                  date: row.period,
                  value: row.quantity,
                }))}
                forecast={points.map((row) => ({
                  date: row.period,
                  value: row.quantity,
                }))}
              />
            ) : (
              <Empty>
                Riwayat tidak tersedia pada 180 hari sebelum batas riwayat.
              </Empty>
            )}
            {prediction && prediction.status !== "available" && (
              <p className="notice warning">
                Prediksi tidak tersedia:{" "}
                {prediction.reason
                  ? noteLabel(prediction.reason)
                  : "riwayat belum cukup"}
                .
              </p>
            )}
            {forecast?.provisional && (
              <p className="muted small">
                Model ini masih sementara. Akurasinya untuk bahan di lokasi ini
                belum ditetapkan.
              </p>
            )}
            <details className="disclosure">
              <summary>Angka riwayat dan prediksi</summary>
              <DataTable
                caption={`Riwayat dan prediksi ${itemName(itemId)}`}
                headers={["Tanggal", "Jenis", num("Jumlah"), "Asal data"]}
              >
                {points.map((point) => (
                  <tr key={`forecast-${point.period}`}>
                    <td>{formatDate(point.period)}</td>
                    <td>Prediksi</td>
                    <td className="num">
                      {quantity(point.quantity, point.unit)}
                    </td>
                    <td>{forecast && modelLabel(forecast)}</td>
                  </tr>
                ))}
                {history.toReversed().map((row) => (
                  <tr key={row.record_id}>
                    <td>{formatDate(row.period)}</td>
                    <td>{targetLabel(row.target_kind)}</td>
                    <td className="num">{quantity(row.quantity, row.unit)}</td>
                    <td>
                      {provenanceLabel(row.provenance.kind)}
                      <small>
                        {row.provenance.origin ?? "Sumber tidak diketahui"}
                      </small>
                    </td>
                  </tr>
                ))}
              </DataTable>
            </details>
          </section>
          {itemRisk && <ItemRisk row={itemRisk} name={itemName(itemId)} />}
          {forecast && (
            <section className="block">
              <div className="section-head">
                <h2>Limbah tercatat, 30 hari terakhir</h2>
                <p>
                  Catatan pembuangan tersimpan, terpisah dari proyeksi di atas.
                </p>
              </div>
              {actualWaste.length ? (
                <ul className="plain-list">
                  {actualWaste.map((metric, index) => (
                    <li key={`${metric.item_id ?? "all"}-${index}`}>
                      <span>
                        {metric.item_id
                          ? itemName(metric.item_id)
                          : "Seluruh lokasi"}
                        <small>{wasteSourceLabel(metric.provenance)}</small>
                      </span>
                      <strong>{quantity(metric.value, metric.unit)}</strong>
                    </li>
                  ))}
                </ul>
              ) : (
                <Empty>Belum ada pembuangan yang dicatat.</Empty>
              )}
            </section>
          )}
        </div>
      </div>
      <Notes
        items={[
          ...new Set(
            [
              ...(forecast?.limitations ?? []),
              ...(risk?.limitations ?? []),
            ].map(readNote),
          ),
        ]}
      />
      <EvidenceRefs
        refs={[
          ...(forecast
            ? ([
                ["Prediksi", forecast.forecast_id],
                ["Kode model", `${forecast.model} ${forecast.model_version}`],
              ] as [string, string][])
            : []),
          ...(risk
            ? ([
                ["Laporan risiko", risk.risk_report_id],
                ["Revisi lokasi", String(risk.location_revision)],
                ["Algoritma risiko", risk.algorithm_version],
              ] as [string, string][])
            : []),
          ["Snapshot", reference.snapshot_id],
          ...(forecast?.input_provenance.map((source): [string, string] => [
            "Sumber riwayat",
            `${source.origin} ${source.version}`,
          ]) ?? []),
        ]}
      />
    </>
  );
}
