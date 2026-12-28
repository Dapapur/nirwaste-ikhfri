"use client";

import { useState, type FormEvent } from "react";
import { request } from "@/app/lib/api";
import {
  Empty,
  ErrorNotice,
  FormField,
  SuccessNotice,
} from "@/components/shared/forms";
import { EvidenceLoader } from "@/features/analysis/evidence-loader";
import type {
  AnalysisProps,
  Forecast,
  Risk,
  Snapshot,
} from "@/features/analysis/types";
import { useEvidence } from "@/features/analysis/use-evidence";
import { useIdempotentPost } from "@/features/analysis/use-idempotent-post";
import { ForecastResults } from "@/features/forecast/forecast-results";
import { todayJakarta } from "@/lib/format";

export function ForecastWorkspace({
  locationId,
  csrfToken,
  canWrite,
  items,
}: AnalysisProps) {
  const base = `/api/v1/locations/${encodeURIComponent(locationId)}`;
  const evidence = useEvidence(locationId, items);
  const post = useIdempotentPost(csrfToken);
  const [asOf, setAsOf] = useState(todayJakarta);
  const [horizon, setHorizon] = useState(7);
  const [excluded, setExcluded] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const selected = items
    .map((item) => item.item_id)
    .filter((id) => !excluded.includes(id));

  async function createAnalysis(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!canWrite || busy) return;
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const snapshot = await post<Snapshot>("snapshot", `${base}/snapshots`, {
        as_of: asOf,
      });
      const created = await post<Forecast>("forecast", `${base}/forecasts`, {
        snapshot_id: snapshot.snapshot_id,
        item_ids: selected,
        horizon_days: horizon,
      });
      const persisted = await request<Forecast>(
        `${base}/forecasts/${created.forecast_id}`,
      );
      const risk = await post<Risk>("risk", `${base}/risk-reports`, {
        snapshot_id: snapshot.snapshot_id,
        forecast_ids: [persisted.forecast_id],
      });
      if (await evidence.load(persisted.forecast_id, risk.risk_report_id))
        setNotice("Prediksi dan laporan risiko tersimpan.");
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Analisis belum berhasil.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      {canWrite && (
        <form
          className="analysis-setup"
          onSubmit={(event) => void createAnalysis(event)}
        >
          <FormField label="Tanggal operasional">
            <input
              type="date"
              required
              value={asOf}
              onChange={(event) => setAsOf(event.target.value)}
            />
          </FormField>
          <FormField label="Rentang prediksi">
            <select
              value={horizon}
              onChange={(event) => setHorizon(Number(event.target.value))}
            >
              {Array.from({ length: 30 }, (_, index) => index + 1).map(
                (days) => (
                  <option key={days} value={days}>
                    {days} hari
                  </option>
                ),
              )}
            </select>
          </FormField>
          <fieldset className="fieldset">
            <legend>Bahan</legend>
            <div className="item-checks">
              {items.map((item) => (
                <label key={item.item_id}>
                  <input
                    type="checkbox"
                    checked={!excluded.includes(item.item_id)}
                    onChange={(event) =>
                      setExcluded((current) =>
                        event.target.checked
                          ? current.filter((id) => id !== item.item_id)
                          : [...current, item.item_id],
                      )
                    }
                  />
                  {item.name}
                </label>
              ))}
              {!items.length && <span className="muted">Belum ada bahan.</span>}
            </div>
          </fieldset>
          <button
            className="button primary"
            disabled={busy || !selected.length}
          >
            {busy ? "Menghitung…" : "Hitung prediksi dan risiko"}
          </button>
        </form>
      )}
      <div className="notice-dock">
        <ErrorNotice error={error || evidence.error} />
        <SuccessNotice value={notice} />
      </div>
      {evidence.loading && !evidence.forecast && !evidence.risk ? (
        <p className="muted" role="status">
          Memuat prediksi dan risiko tersimpan…
        </p>
      ) : evidence.forecast || evidence.risk ? (
        <div aria-busy={evidence.loading}>
          <ForecastResults
            key={`${evidence.forecast?.forecast_id}-${evidence.risk?.risk_report_id}`}
            forecast={evidence.forecast}
            risk={evidence.risk}
            historical={evidence.historical}
            actualWaste={evidence.actualWaste}
            items={items}
          />
        </div>
      ) : (
        !evidence.error && (
          <Empty>
            Belum ada prediksi untuk data saat ini.{" "}
            {canWrite
              ? "Pilih tanggal dan bahan, lalu hitung prediksi pertama."
              : "Operator lokasi dapat menghitungnya."}
          </Empty>
        )
      )}
      <EvidenceLoader
        forecast={evidence.forecast}
        risk={evidence.risk}
        loading={evidence.loading || busy}
        load={evidence.load}
      />
    </>
  );
}
