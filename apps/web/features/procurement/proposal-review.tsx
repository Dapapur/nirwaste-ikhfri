import { useState } from "react";
import { EvidenceRefs } from "@/components/shared/evidence";
import { Empty } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import type { Plan, Proposal } from "@/features/analysis/types";
import { BudgetSummary } from "@/features/procurement/budget-summary";
import {
  DecisionDialog,
  type DecisionAction,
} from "@/features/procurement/decision-dialog";
import { PlanLines, type PlanContext } from "@/features/procurement/plan-lines";
import { formatDate, formatInstant } from "@/lib/format";
import { modelLabel } from "@/lib/labels";

const closedReason: Partial<Record<Proposal["status"], string>> = {
  approved: "Proposal sudah disetujui. Tidak ada pesanan yang dikirim.",
  rejected: "Proposal sudah ditolak.",
  expired:
    "Masa berlaku proposal sudah lewat. Susun rencana baru untuk mengajukan lagi.",
  stale:
    "Data lokasi berubah setelah proposal dibuat. Hitung ulang prediksi, lalu susun rencana baru.",
};

export function ProposalReview({
  proposals,
  proposal,
  plan,
  loading,
  busy,
  canWrite,
  inspect,
  reload,
  decide,
  context,
}: {
  proposals: Proposal[];
  proposal: Proposal | null;
  plan: Plan | null;
  loading: boolean;
  busy: boolean;
  canWrite: boolean;
  inspect: (proposalId: string) => Promise<void>;
  reload: () => Promise<void>;
  decide: (action: DecisionAction, reason: string) => Promise<void>;
  context: PlanContext;
}) {
  const [action, setAction] = useState<DecisionAction | null>(null);
  if (!proposals.length && !proposal)
    return loading ? (
      <p className="band muted" role="status">
        Memuat proposal…
      </p>
    ) : (
      <section className="band">
        <Empty>
          Belum ada proposal di lokasi ini.{" "}
          {canWrite && "Buka Susun rencana untuk membuat proposal pertama."}
        </Empty>
      </section>
    );

  return (
    <>
      <section className="band proposal-bar" aria-label="Daftar proposal">
        <div className="proposal-strip">
          {proposals.map((row) => (
            <button
              key={row.proposal_id}
              type="button"
              aria-current={row.proposal_id === proposal?.proposal_id}
              onClick={() => void inspect(row.proposal_id)}
            >
              <Status value={row.status} />
              <small title={row.proposal_id}>
                {formatInstant(row.created_at)}, {row.proposal_id.slice(0, 8)}
              </small>
            </button>
          ))}
        </div>
        <button
          className="link-button"
          onClick={() => void reload()}
          disabled={busy || loading}
        >
          Muat ulang
        </button>
      </section>
      {!proposal && (
        <section className="band">
          {loading ? (
            <p className="muted" role="status">
              Memuat detail proposal…
            </p>
          ) : (
            <Empty>Pilih proposal untuk melihat rinciannya.</Empty>
          )}
        </section>
      )}
      {proposal && (
        <section className="band review" aria-busy={loading}>
          <article>
            <div className="section-head">
              <h2>
                Rencana{" "}
                {plan
                  ? `${formatDate(plan.cutoff)}, ${plan.horizon_days} hari`
                  : "pengadaan"}
              </h2>
            </div>
            {plan && <PlanLines plan={plan} {...context} />}
            <EvidenceRefs
              title="Bukti lengkap proposal"
              refs={[
                [
                  "Proposal",
                  `${proposal.proposal_id} (versi ${proposal.version})`,
                ],
                ["Rencana", proposal.plan_id],
                ["Snapshot", proposal.snapshot_id],
                ["Laporan risiko", proposal.risk_report_id],
                ["Revisi lokasi", String(proposal.location_revision)],
                ...(plan?.forecasts.map((row): [string, string] => [
                  "Prediksi",
                  row.forecast_id,
                ]) ?? []),
              ]}
              raw={proposal.evidence}
            />
          </article>
          <aside className="decision-rail" aria-label="Keputusan">
            <Status value={proposal.status} />
            {plan && <BudgetSummary plan={plan} itemName={context.itemName} />}
            <dl className="facts">
              <div>
                <dt>Berlaku sampai</dt>
                <dd>{formatInstant(proposal.expires_at)}</dd>
              </div>
              {plan && (
                <div>
                  <dt>Prediksi</dt>
                  <dd>
                    {plan.forecasts.map(modelLabel).join(", ") ||
                      "Tidak tersedia"}
                  </dd>
                </div>
              )}
            </dl>
            <p>
              {closedReason[proposal.status] ??
                (canWrite
                  ? "Keputusan ada pada Anda. Persetujuan hanya dicatat; NIRWASTE tidak mengirim pesanan atau pembayaran."
                  : "Menunggu keputusan operator. Akses Anda baca saja.")}
            </p>
            {canWrite && proposal.status === "pending" && plan && (
              <div className="actions">
                <button
                  className="button primary"
                  onClick={() => setAction("approve")}
                >
                  Setujui…
                </button>
                <button
                  className="button destructive"
                  onClick={() => setAction("reject")}
                >
                  Tolak…
                </button>
              </div>
            )}
          </aside>
          <DecisionDialog
            action={action}
            plan={plan}
            itemName={context.itemName}
            busy={busy}
            onClose={() => setAction(null)}
            onDecide={async (chosen, reason) => {
              await decide(chosen, reason);
              setAction(null);
            }}
          />
        </section>
      )}
    </>
  );
}
