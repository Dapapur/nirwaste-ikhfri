import Link from "next/link";
import {
  CheckCircleIcon,
  MinusCircleIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import type { Item } from "@/app/lib/api";
import { EvidenceRefs, Notes } from "@/components/shared/evidence";
import type {
  AgentResponse,
  ToolExecution,
} from "@/features/agent/agent-protocol";
import {
  answerLabels,
  failureLabels,
  toolLabels,
} from "@/features/agent/agent-labels";
import { ToolEvidence } from "@/features/agent/tool-evidence";
import { modelLabel, noteLabel } from "@/lib/labels";

const steps: Record<
  ToolExecution["status"],
  { label: string; tone: string; icon: typeof CheckCircleIcon }
> = {
  ok: { label: "Terverifikasi", tone: "good", icon: CheckCircleIcon },
  partial: { label: "Sebagian", tone: "attention", icon: WarningIcon },
  unavailable: {
    label: "Tidak tersedia",
    tone: "neutral",
    icon: MinusCircleIcon,
  },
  rejected: { label: "Ditolak", tone: "risk", icon: WarningIcon },
};

function heading(result: AgentResponse) {
  if (result.answer_source === "verified_fallback")
    return "Proposal terverifikasi, tanpa ringkasan Gemini";
  if (result.status === "ok") return "Pemeriksaan selesai";
  if (result.status === "partial") return "Pemeriksaan selesai sebagian";
  return "Asisten tidak tersedia";
}

export function AgentResult({
  result,
  items,
  durationMs,
}: {
  result: AgentResponse;
  items: Item[];
  durationMs: number | null;
}) {
  const failure =
    result.failure_code &&
    (failureLabels[result.failure_code] ??
      `Kode server: ${result.failure_code}`);
  const answer =
    result.answer_source === "verified_fallback"
      ? "Persediaan, prediksi, risiko limbah, dan rencana pengadaan telah diperiksa dari data tersimpan. Angka di bawah berasal dari perhitungan server, bukan dari Gemini."
      : result.answer && (answerLabels[result.answer] ?? result.answer);
  // Every successful execution already carries its verified result in the timeline.
  const shown = new Set(
    result.tool_executions.map((step) => JSON.stringify(step.result)),
  );
  const extra = result.verified_results.filter(
    (value) => !shown.has(JSON.stringify(value)),
  );

  const pending = result.proposal_id && result.proposal_status === "pending";
  // Server sentences are fixed; anything else is the provider's own wording.
  const source =
    result.answer_source === "verified_fallback"
      ? "Ringkasan dari perhitungan server"
      : result.answer && answerLabels[result.answer]
        ? "Pesan sistem"
        : "Narasi Gemini. Cocokkan dengan bukti alat di bawah.";

  return (
    <>
      <div className={`outcome ${pending ? "" : "single"}`}>
        <div>
          <h2>{heading(result)}</h2>
          {answer && (
            <>
              <p className="source">{source}</p>
              <p className="narrative">{answer}</p>
            </>
          )}
          {failure && (
            <p className="notice warning">
              <WarningIcon size={18} weight="fill" aria-hidden="true" />
              {failure}
            </p>
          )}
        </div>
        {pending && (
          <div className="handoff">
            <strong>Proposal menunggu keputusan Anda</strong>
            <p>Asisten tidak menyetujui proposal atau mengirim pesanan.</p>
            <Link
              className="button primary"
              href={`/procurement?proposal_id=${encodeURIComponent(result.proposal_id!)}`}
            >
              Tinjau proposal
            </Link>
          </div>
        )}
      </div>
      {result.tool_executions.length > 0 && (
        <section style={{ marginTop: 32 }}>
          <div className="section-head">
            <div>
              <h2>Alat yang dijalankan</h2>
              <p>
                Buka satu baris untuk melihat bukti yang dikembalikan server.
              </p>
            </div>
          </div>
          <ol className="steps">
            {result.tool_executions.map((execution, index) => {
              const step = steps[execution.status];
              const Icon = step.icon;
              const label =
                toolLabels[execution.name]?.[0] ??
                execution.name.replaceAll("_", " ");
              return (
                <li key={`${execution.name}-${index}`}>
                  <details>
                    <summary>
                      {label}
                      <span className={`status ${step.tone}`}>
                        <Icon size={16} weight="fill" aria-hidden="true" />
                        {step.label}
                      </span>
                    </summary>
                    <div>
                      {execution.result && (
                        <ToolEvidence
                          value={execution.result}
                          items={items}
                          label={label}
                        />
                      )}
                      {execution.error_code && (
                        <p className="muted small">
                          {failureLabels[execution.error_code] ??
                            `Kode server: ${execution.error_code}`}
                        </p>
                      )}
                    </div>
                  </details>
                </li>
              );
            })}
          </ol>
        </section>
      )}
      {extra.map((value, index) => (
        <section key={index} style={{ marginTop: 32 }}>
          <h2>Hasil terverifikasi</h2>
          <ToolEvidence
            value={value}
            items={items}
            label="Hasil terverifikasi"
          />
        </section>
      ))}
      <div style={{ marginTop: 28 }}>
        <Notes
          items={[
            ...new Set([
              ...result.forecast_models.map(
                (model) => `Model prediksi: ${modelLabel(model)}.`,
              ),
              ...result.limitations.map(noteLabel),
            ]),
          ]}
        />
        <EvidenceRefs
          title="Referensi pemeriksaan"
          refs={[
            ["ID pemeriksaan", result.run_id],
            ...(durationMs === null
              ? []
              : ([
                  [
                    "Lama proses",
                    `${(durationMs / 1000).toLocaleString("id-ID", { maximumFractionDigits: 1 })} detik`,
                  ],
                ] as [string, string][])),
            ...(typeof result.token_usage?.total === "number"
              ? ([["Token Gemini", String(result.token_usage.total)]] as [
                  string,
                  string,
                ][])
              : []),
            ...result.evidence_ids.map((id): [string, string] => ["Bukti", id]),
          ]}
        />
      </div>
    </>
  );
}
