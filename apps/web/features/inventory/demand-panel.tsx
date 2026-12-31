"use client";

import Link from "next/link";
import { useEffect, useRef, useState } from "react";
import { request, type DemandRecord, type Page } from "@/app/lib/api";
import type { Forecast } from "@/features/analysis/types";
import { DataTable, num } from "@/components/shared/data-table";
import { ForecastChart } from "@/components/charts/forecast-chart";
import { Empty, ErrorNotice, FormField } from "@/components/shared/forms";
import { endpoint, formatDate, quantity } from "@/lib/format";
import { modelLabel, provenanceLabel, targetLabel } from "@/lib/labels";

export function DemandPanel({
  locationId,
  selectedItem,
  itemName,
  from,
  to,
  provenance,
  forecastId,
}: {
  locationId: string;
  selectedItem: string;
  itemName: string;
  from: string;
  to: string;
  provenance: string;
  forecastId: string | null;
}) {
  const [records, setRecords] = useState<DemandRecord[]>([]);
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [target, setTarget] = useState("");
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const requestVersion = useRef(0);

  useEffect(() => {
    const controller = new AbortController();
    const version = ++requestVersion.current;

    void (async () => {
      try {
        const base = endpoint(locationId, "");
        const history: DemandRecord[] = [];
        let cursor: string | null = null;
        do {
          const query = new URLSearchParams({
            item_id: selectedItem,
            from,
            to,
            limit: "100",
          });
          if (cursor) query.set("cursor", cursor);
          const page = await request<Page<DemandRecord>>(
            `${base}demand?${query}`,
            { signal: controller.signal },
          );
          history.push(...page.items);
          cursor = page.next_cursor;
        } while (cursor);
        const savedForecast = forecastId
          ? await request<Forecast>(`${base}forecasts/${forecastId}`, {
              signal: controller.signal,
            })
          : null;
        if (version === requestVersion.current) {
          setRecords(
            history.filter(
              (row) =>
                provenance === "all" || row.provenance.kind === provenance,
            ),
          );
          setForecast(savedForecast);
          setLoading(false);
        }
      } catch (cause) {
        if (cause instanceof DOMException && cause.name === "AbortError")
          return;
        if (version === requestVersion.current) {
          setError(
            cause instanceof Error
              ? cause.message
              : "Grafik belum dapat dimuat.",
          );
          setLoading(false);
        }
      }
    })();
    return () => controller.abort();
  }, [locationId, selectedItem, from, to, provenance, forecastId]);

  const targets = [...new Set(records.map((row) => row.target_kind))].sort();
  const selectedTarget = targets.includes(target) ? target : (targets[0] ?? "");
  const history = records
    .filter((record) => record.target_kind === selectedTarget)
    .sort((a, b) => a.period.localeCompare(b.period));
  const prediction = forecast?.items.find(
    (item) =>
      item.item_id === selectedItem &&
      item.status === "available" &&
      item.target_kind === selectedTarget,
  );
  const predicted = prediction?.points ?? [];
  const unit = history[0]?.unit ?? prediction?.unit ?? "";

  return (
    <section className="demand-panel" aria-busy={loading}>
      <div className="section-head">
        <div>
          <h2>Permintaan harian {itemName}</h2>
          {!loading && !error && !(forecast && prediction) && (
            <p>Belum ada prediksi untuk data saat ini.</p>
          )}
        </div>
        <Link className="text-link small" href="/demand">
          Riwayat lengkap
        </Link>
        {targets.length > 1 && (
          <FormField label="Jenis catatan">
            <select
              value={selectedTarget}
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
      <div className="chart-space">
        {loading ? (
          <p className="muted" role="status">
            Memuat riwayat permintaan…
          </p>
        ) : error ? (
          <ErrorNotice error={error} />
        ) : history.length || predicted.length ? (
          <ForecastChart
            label={`Permintaan harian ${itemName} dalam ${unit}: ${history.length} hari riwayat dan ${predicted.length} hari prediksi`}
            unit={unit}
            height={272}
            historyLabel={
              selectedTarget && `Riwayat: ${targetLabel(selectedTarget)}`
            }
            forecastLabel={forecast ? `Prediksi: ${modelLabel(forecast)}` : ""}
            history={history.map((row) => ({
              date: row.period,
              value: row.quantity,
            }))}
            forecast={predicted.map((row) => ({
              date: row.period,
              value: row.quantity,
            }))}
          />
        ) : (
          <Empty>
            Tidak ada catatan permintaan pada periode ini. Ubah periode atau
            impor riwayat di halaman Permintaan.
          </Empty>
        )}
      </div>
      {(history.length > 0 || predicted.length > 0) && (
        <details className="disclosure">
          <summary>Angka pada grafik</summary>
          <DataTable
            caption={`Angka permintaan ${itemName}`}
            headers={["Tanggal", "Jenis", num("Jumlah"), "Asal data"]}
          >
            {predicted.map((row) => (
              <tr key={`forecast-${row.period}`}>
                <td>{formatDate(row.period)}</td>
                <td>Prediksi</td>
                <td className="num">{quantity(row.quantity, row.unit)}</td>
                <td>{forecast && modelLabel(forecast)}</td>
              </tr>
            ))}
            {history.toReversed().map((row) => (
              <tr key={row.record_id}>
                <td>{formatDate(row.period)}</td>
                <td>{targetLabel(row.target_kind)}</td>
                <td className="num">{quantity(row.quantity, row.unit)}</td>
                <td>{provenanceLabel(row.provenance.kind)}</td>
              </tr>
            ))}
          </DataTable>
        </details>
      )}
    </section>
  );
}
