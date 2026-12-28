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

  return (
    <>
      <h2>{heading(result)}</h2>
      {answer && <p>{answer}</p>}
      {failure && (
        <p className="notice warning">
          <WarningIcon size={18} weight="fill" aria-hidden="true" />
          {failure}
        </p>
      )}
      {result.proposal_id && result.proposal_status === "pending" && (
        <div className="handoff on-deep">
          <div>
            <strong>Proposal menunggu keputusan Anda</strong>
            <p>Asisten tidak menyetujui proposal atau mengirim pesanan.</p>
          </div>
          <Link
            className="button on-deep"
            href={`/procurement?proposal_id=${encodeURIComponent(result.proposal_id)}`}
          >
            Tinjau proposal
          </Link>
        </div>
      )}
      {result.tool_executions.length > 0 && (
        <section>
          <div className="section-head">
            <h2>Langkah yang dijalankan</h2>
          </div>
          <ol className="timeline">
            {result.tool_executions.map((execution, index) => {
              const step = steps[execution.status];
              const Icon = step.icon;
              const label =
                toolLabels[execution.name]?.[0] ??
                execution.name.replaceAll("_", " ");
              return (
                <li key={`${execution.name}-${index}`}>
                  <Icon
                    className={step.tone}
                    size={20}
                    weight="fill"
                    aria-hidden="true"
                  />
                  <details>
                    <summary>
                      {label}
                      <small>{step.label}</small>
                    </summary>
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
                  </details>
                </li>
              );
            })}
          </ol>
        </section>
      )}
      {extra.map((value, index) => (
        <section key={index}>
          <h2>Hasil terverifikasi</h2>
          <ToolEvidence
            value={value}
            items={items}
            label="Hasil terverifikasi"
          />
        </section>
      ))}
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
    </>
  );
}
