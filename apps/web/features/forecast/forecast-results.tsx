import { useState, type ReactNode } from "react";
import type { DemandRecord, Item } from "@/app/lib/api";
import { DataTable, num } from "@/components/shared/data-table";
import { ForecastChart } from "@/components/charts/forecast-chart";
import { Empty } from "@/components/shared/forms";
import type { ActualWaste, Forecast, Risk } from "@/features/analysis/types";
import { AnalysisBasis } from "@/features/forecast/analysis-basis";
import { BatchEvidence } from "@/features/forecast/batch-evidence";
import { IngredientNav } from "@/features/forecast/ingredient-nav";
import { ItemRisk } from "@/features/forecast/item-risk";
import { formatDate, quantity } from "@/lib/format";
import {
  modelLabel,
  noteLabel,
  provenanceLabel,
  targetLabel,
} from "@/lib/labels";

const CHART_DAYS = 42;

export function ForecastResults({
  forecast,
  risk,
  historical,
  actualWaste,
  items,
  loader,
}: {
  forecast: Forecast | null;
  risk: Risk | null;
  historical: DemandRecord[];
  actualWaste: ActualWaste;
  items: Item[];
  loader: ReactNode;
}) {
  const reference = (forecast ?? risk)!;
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
  const name = itemName(itemId);

  return (
    <>
      <div className="result-nav">
        <p>
          Hasil tersimpan: {itemIds.length} bahan, batas riwayat{" "}
          {formatDate(reference.cutoff)}, {reference.horizon_days} hari ke depan
        </p>
        <IngredientNav
          itemIds={itemIds}
          itemName={itemName}
          risk={risk}
          value={itemId}
          onChange={setItemId}
        />
      </div>
      <div className="band analysis-split">
        <section>
          <div className="section-head">
            <div>
              <h2>Permintaan {name}</h2>
              {(history.length > 0 || points.length > 0) && (
                <p>
                  {target ? `${targetLabel(target)}, ` : "Riwayat "}
                  {CHART_DAYS} hari terakhir
                  {points.length > 0 && ` dan ${points.length} hari prediksi`}
                </p>
              )}
            </div>
          </div>
          {history.length || points.length ? (
            <ForecastChart
              label={`Permintaan harian ${name} dalam ${unit}: riwayat terakhir dan ${points.length} hari prediksi`}
              unit={unit}
              height={340}
              forecastLabel={
                forecast ? `Prediksi: ${modelLabel(forecast)}` : undefined
              }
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
              {forecast
                ? "Riwayat tidak tersedia pada 180 hari sebelum batas riwayat."
                : "Prediksi tidak termasuk dalam bukti yang dimuat."}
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
          {(history.length > 0 || points.length > 0) && (
            <details className="disclosure">
              <summary>Angka riwayat dan prediksi</summary>
              <DataTable
                caption={`Riwayat dan prediksi ${name}`}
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
          )}
        </section>
        <ItemRisk row={itemRisk} name={name} horizon={reference.horizon_days} />
      </div>
      {itemRisk && <BatchEvidence row={itemRisk} name={name} />}
      <AnalysisBasis
        forecast={forecast}
        risk={risk}
        actualWaste={actualWaste}
        itemName={itemName}
        isItem={(id) => items.some((item) => item.item_id === id)}
        loader={loader}
      />
    </>
  );
}
