import type { ReactNode } from "react";
import { InfoIcon } from "@phosphor-icons/react";
import { EvidenceRefs, Notes } from "@/components/shared/evidence";
import { Empty } from "@/components/shared/forms";
import type { ActualWaste, Forecast, Risk } from "@/features/analysis/types";
import { formatDate, quantity } from "@/lib/format";
import {
  modelLabel,
  noteLabel,
  provenanceLabel,
  wasteSourceLabel,
} from "@/lib/labels";

/** Model, cutoff, provenance and limits of the result, read as one record. */
export function AnalysisBasis({
  forecast,
  risk,
  actualWaste,
  itemName,
  isItem,
  loader,
}: {
  forecast: Forecast | null;
  risk: Risk | null;
  actualWaste: ActualWaste;
  itemName: (id: string) => string;
  isItem: (id: string) => boolean;
  /** Opens other saved evidence, next to the IDs of this one. */
  loader: ReactNode;
}) {
  const reference = (forecast ?? risk)!;
  // Forecast notes arrive as "<item id>: <reason>".
  const readNote = (note: string) => {
    const [id, ...rest] = note.split(": ");
    return rest.length && isItem(id)
      ? `${itemName(id)}: ${noteLabel(rest.join(": "))}`
      : noteLabel(note);
  };
  const facts: [label: string, value: string][] = [
    ...(forecast
      ? ([
          ["Model", modelLabel(forecast)],
          [
            "Asal riwayat",
            [
              ...new Set(
                forecast.input_provenance.map((source) =>
                  provenanceLabel(source.kind),
                ),
              ),
            ].join(", ") || "Tidak tersedia",
          ],
        ] as [string, string][])
      : []),
    ["Batas riwayat", formatDate(reference.cutoff)],
    ["Rentang", `${reference.horizon_days} hari`],
  ];
  return (
    <section className="band ruled analysis-split">
      <div className="basis">
        <h2>Dasar analisis</h2>
        <dl className="facts">
          {facts.map(([label, value]) => (
            <div key={label}>
              <dt>{label}</dt>
              <dd>{value}</dd>
            </div>
          ))}
        </dl>
        {forecast?.provisional && (
          <p className="provisional">
            <InfoIcon size={18} aria-hidden="true" />
            Model ini masih sementara. Akurasinya untuk bahan di lokasi ini
            belum ditetapkan.
          </p>
        )}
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
        <div>
          <EvidenceRefs
            refs={[
              ...(forecast
                ? ([
                    ["Prediksi", forecast.forecast_id],
                    [
                      "Kode model",
                      `${forecast.model} ${forecast.model_version}`,
                    ],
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
          {loader}
        </div>
      </div>
      {forecast && (
        <section className="recorded">
          <h3>Limbah tercatat, 30 hari terakhir</h3>
          {actualWaste.length ? (
            <ul className="rows">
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
    </section>
  );
}
