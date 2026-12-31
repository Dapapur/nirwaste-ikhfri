"use client";

import { useState, type FormEvent } from "react";
import { request } from "@/app/lib/api";
import { useWorkspace } from "@/features/workspace/provider";
import { PageHeader } from "@/components/layout/page-header";
import { Empty, ErrorNotice, SuccessNotice } from "@/components/shared/forms";
import { EvidenceLoader } from "@/features/analysis/evidence-loader";
import type {
  AnalysisProps,
  Forecast,
  Risk,
  Snapshot,
} from "@/features/analysis/types";
import { useEvidence } from "@/features/analysis/use-evidence";
import { useIdempotentPost } from "@/features/analysis/use-idempotent-post";
import { AnalysisToolbar } from "@/features/forecast/analysis-toolbar";
import { ForecastResults } from "@/features/forecast/forecast-results";
import { todayJakarta } from "@/lib/format";

export function ForecastWorkspace({
  locationId,
  csrfToken,
  canWrite,
  items,
}: AnalysisProps) {
  const base = `/api/v1/locations/${encodeURIComponent(locationId)}`;
  const { pageError } = useWorkspace();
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

  const hasResult = Boolean(evidence.forecast || evidence.risk);
  const loader = (
    <EvidenceLoader
      forecast={evidence.forecast}
      risk={evidence.risk}
      loading={evidence.loading || busy}
      load={evidence.load}
    />
  );

  return (
    <>
      <PageHeader title="Prediksi dan risiko">
        {canWrite && (
          <AnalysisToolbar
            asOf={asOf}
            horizon={horizon}
            items={items}
            excluded={excluded}
            itemsUnavailable={Boolean(pageError)}
            busy={busy}
            onAsOf={setAsOf}
            onHorizon={setHorizon}
            onExcluded={setExcluded}
            onSubmit={(event) => void createAnalysis(event)}
          />
        )}
      </PageHeader>
      <div className="notice-dock">
        <ErrorNotice error={error || evidence.error} />
        <SuccessNotice value={notice} />
      </div>
      {evidence.loading && !hasResult ? (
        <p className="band muted" role="status">
          Memuat prediksi dan risiko tersimpan…
        </p>
      ) : hasResult ? (
        <div aria-busy={evidence.loading}>
          <ForecastResults
            key={`${evidence.forecast?.forecast_id}-${evidence.risk?.risk_report_id}`}
            forecast={evidence.forecast}
            risk={evidence.risk}
            historical={evidence.historical}
            actualWaste={evidence.actualWaste}
            items={items}
            loader={loader}
          />
        </div>
      ) : (
        !evidence.error &&
        !pageError && (
          <section className="band">
            <Empty>
              Belum ada prediksi untuk data saat ini.{" "}
              {canWrite
                ? "Pilih tanggal dan bahan, lalu hitung prediksi pertama."
                : "Operator lokasi dapat menghitungnya."}
            </Empty>
          </section>
        )
      )}
      {!hasResult && <div className="band">{loader}</div>}
    </>
  );
}
