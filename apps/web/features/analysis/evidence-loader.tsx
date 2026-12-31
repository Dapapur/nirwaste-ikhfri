import type { FormEvent } from "react";
import { FormField } from "@/components/shared/forms";
import type { Forecast, Risk } from "@/features/analysis/types";

export function EvidenceLoader({
  forecast,
  risk,
  loading,
  load,
}: {
  forecast: Forecast | null;
  risk: Risk | null;
  loading: boolean;
  load: (forecastId: string, riskId: string) => Promise<boolean>;
}) {
  function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const data = new FormData(event.currentTarget);
    void load(
      String(data.get("forecast_id") ?? ""),
      String(data.get("risk_id") ?? ""),
    );
  }
  return (
    <details className="disclosure">
      <summary>Muat bukti lain dengan ID</summary>
      <form
        className="toolbar"
        key={`${forecast?.forecast_id}-${risk?.risk_report_id}`}
        onSubmit={submit}
      >
        <FormField label="ID prediksi" wide>
          <input
            name="forecast_id"
            autoComplete="off"
            defaultValue={forecast?.forecast_id}
          />
        </FormField>
        <FormField label="ID laporan risiko" wide>
          <input
            name="risk_id"
            autoComplete="off"
            defaultValue={risk?.risk_report_id}
          />
        </FormField>
        <button className="button secondary" disabled={loading}>
          {loading ? "Memuat…" : "Muat bukti"}
        </button>
      </form>
    </details>
  );
}
