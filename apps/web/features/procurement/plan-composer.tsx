import Link from "next/link";
import { useState, type FormEvent } from "react";
import { request, type Item } from "@/app/lib/api";
import { Empty, ErrorNotice, FormField } from "@/components/shared/forms";
import { Status } from "@/components/shared/status";
import { EvidenceLoader } from "@/features/analysis/evidence-loader";
import type { Plan } from "@/features/analysis/types";
import type { useEvidence } from "@/features/analysis/use-evidence";
import type { useIdempotentPost } from "@/features/analysis/use-idempotent-post";
import { BudgetSummary } from "@/features/procurement/budget-summary";
import { ConstraintTable } from "@/features/procurement/constraint-table";
import { PlanLines, type PlanContext } from "@/features/procurement/plan-lines";
import { formatDate } from "@/lib/format";
import { modelLabel } from "@/lib/labels";

const validQuantity = (value: string, allowZero: boolean) =>
  /^(?:0|[1-9][0-9]{0,14})(?:\.[0-9]{1,3})?$/.test(value) &&
  (allowZero || Number(value) > 0);

export function PlanComposer({
  base,
  items,
  evidence,
  post,
  context,
  proposing,
  propose,
}: {
  base: string;
  items: Item[];
  evidence: ReturnType<typeof useEvidence>;
  post: ReturnType<typeof useIdempotentPost>;
  context: PlanContext;
  proposing: boolean;
  propose: (plan: Plan) => Promise<void>;
}) {
  const [budget, setBudget] = useState("");
  const [priority, setPriority] = useState<Record<string, string>>({});
  const [bounds, setBounds] = useState<Record<string, string>>({});
  const [safety, setSafety] = useState<Record<string, string>>({});
  const [plan, setPlan] = useState<Plan | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const { forecast, risk } = evidence;
  const compatible = Boolean(
    forecast &&
    risk &&
    forecast.snapshot_id === risk.snapshot_id &&
    forecast.cutoff === risk.cutoff &&
    forecast.horizon_days === risk.horizon_days &&
    risk.forecasts.some((row) => row.forecast_id === forecast.forecast_id),
  );
  const covered = new Set(forecast?.items.map((row) => row.item_id));
  const canCreate =
    compatible &&
    risk?.status !== "unavailable" &&
    covered.size === items.length &&
    items.every((item) => covered.has(item.item_id));

  async function create(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (busy || !risk || !forecast) return;
    const budgetIdr = /^\d+$/.test(budget) ? Number(budget) : Number.NaN;
    if (!Number.isSafeInteger(budgetIdr)) {
      setError("Anggaran harus berupa bilangan bulat rupiah, minimal nol.");
      return;
    }
    if (!canCreate) {
      setError("Prediksi dan risiko harus cocok dan mencakup semua bahan.");
      return;
    }
    const ranks = items.map((item) => priority[item.item_id] ?? "");
    const ordered = items
      .map((item) => item.item_id)
      .sort((a, b) => Number(priority[a]) - Number(priority[b]));
    if (
      ranks.some(
        (value) =>
          !/^\d+$/.test(value) ||
          Number(value) < 1 ||
          Number(value) > items.length,
      ) ||
      new Set(ranks).size !== items.length
    ) {
      setError("Beri setiap bahan satu urutan prioritas yang berbeda.");
      return;
    }
    if (
      ordered.some(
        (id) =>
          !validQuantity(bounds[id] ?? "", false) ||
          (safety[id]?.trim() && !validQuantity(safety[id], true)),
      )
    ) {
      setError(
        "Pembelian maksimum harus lebih dari nol. Gunakan titik desimal dan paling banyak tiga angka di belakangnya.",
      );
      return;
    }
    setBusy(true);
    setError("");
    try {
      const created = await post<Plan>(
        "procurement-plan",
        `${base}/procurement-plans`,
        {
          snapshot_id: risk.snapshot_id,
          risk_report_id: risk.risk_report_id,
          forecast_ids: risk.forecasts.map((row) => row.forecast_id),
          budget_idr: budgetIdr,
          item_priority: ordered,
          order_bounds: Object.fromEntries(
            ordered.map((id) => [id, bounds[id]]),
          ),
          safety_stock_targets: Object.fromEntries(
            ordered
              .filter((id) => safety[id]?.trim())
              .map((id) => [id, safety[id]]),
          ),
        },
      );
      setPlan(
        await request<Plan>(`${base}/procurement-plans/${created.plan_id}`),
      );
    } catch (cause) {
      setError(
        cause instanceof Error ? cause.message : "Rencana belum berhasil.",
      );
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <div className="band compose">
        <section>
          <div className="section-head">
            <div>
              <h2>Batas dari operator</h2>
              <p>
                Prioritas 1 dipenuhi lebih dahulu. Pembelian maksimum dan stok
                aman memakai satuan bahan.
              </p>
            </div>
          </div>
          <form className="form-stack" onSubmit={(event) => void create(event)}>
            <ConstraintTable
              {...{
                items,
                priority,
                setPriority,
                bounds,
                setBounds,
                safety,
                setSafety,
              }}
            />
            <div className="toolbar">
              <FormField label="Anggaran maksimum (IDR)" wide>
                <input
                  type="number"
                  min="0"
                  step="1"
                  required
                  value={budget}
                  onChange={(event) => setBudget(event.target.value)}
                />
              </FormField>
              <button
                className="button primary"
                disabled={busy || !canCreate || !items.length}
              >
                {busy ? "Menghitung…" : "Hitung rencana"}
              </button>
            </div>
            <ErrorNotice error={error || evidence.error} />
          </form>
        </section>
        <aside aria-label="Dasar perhitungan">
          <h2>Dasar perhitungan</h2>
          {evidence.loading ? (
            <p className="muted" role="status">
              Memuat prediksi dan risiko tersimpan…
            </p>
          ) : (
            <>
              {forecast && risk && (
                <dl className="rows">
                  <div>
                    <dt>Batas riwayat</dt>
                    <dd>{formatDate(forecast.cutoff)}</dd>
                  </div>
                  <div>
                    <dt>Rentang</dt>
                    <dd>{forecast.horizon_days} hari</dd>
                  </div>
                  <div>
                    <dt>Model</dt>
                    <dd>{modelLabel(forecast)}</dd>
                  </div>
                  <div>
                    <dt>Laporan risiko</dt>
                    <dd>
                      <Status value={risk.status} />
                    </dd>
                  </div>
                </dl>
              )}
              {!canCreate && (
                <p className="notice warning">
                  <span>
                    {forecast && risk
                      ? risk.status === "unavailable"
                        ? "Laporan risiko ini tidak memiliki proyeksi yang dapat dipakai. "
                        : "Prediksi dan risiko ini tidak cocok atau belum mencakup semua bahan. "
                      : "Rencana memerlukan prediksi dan laporan risiko. "}
                    <Link className="text-link" href="/forecast">
                      Hitung prediksi untuk semua bahan
                    </Link>
                  </span>
                </p>
              )}
            </>
          )}
          <EvidenceLoader
            forecast={forecast}
            risk={risk}
            loading={evidence.loading}
            load={evidence.load}
          />
        </aside>
      </div>
      <section className="band ruled" aria-live="polite">
        {plan ? (
          <div className="review">
            <article>
              <div className="section-head">
                <h2>Rencana tersimpan</h2>
                <Status value={plan.status} />
              </div>
              <PlanLines plan={plan} {...context} />
            </article>
            <aside className="decision-rail" aria-label="Pengajuan">
              <BudgetSummary
                plan={plan}
                itemName={(id) =>
                  items.find((item) => item.item_id === id)?.name ?? "Bahan"
                }
              />
              <p>
                Proposal menyalin bukti rencana ini dan menunggu keputusan
                operator.
              </p>
              <button
                className="button primary"
                disabled={proposing}
                onClick={() => void propose(plan)}
              >
                {proposing ? "Membuat proposal…" : "Ajukan untuk ditinjau"}
              </button>
            </aside>
          </div>
        ) : (
          <Empty>Hasil perhitungan akan tampil di sini sebelum diajukan.</Empty>
        )}
      </section>
    </>
  );
}
