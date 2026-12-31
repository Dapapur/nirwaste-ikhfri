import Link from "next/link";
import { ArrowRightIcon, ShoppingCartIcon } from "@phosphor-icons/react";
import { IngredientThumb } from "@/components/shared/ingredient";
import type { Plan } from "@/features/analysis/types";
import {
  isPositive,
  metricText,
  type Metric,
} from "@/features/metrics/metrics";
import { BudgetSummary } from "@/features/procurement/budget-summary";
import { quantity } from "@/lib/format";
import { noteLabel } from "@/lib/labels";

/** The one dark surface: what the plan costs, then the decision it waits for. */
export function ProcurementPanel({
  named,
  plan,
  canWrite,
  itemName,
}: {
  named: (name: string) => Metric[];
  plan: Plan | null;
  canWrite: boolean;
  itemName: (id?: string) => string;
}) {
  const decided = [
    ["disetujui", named("proposals.approved")[0]],
    ["ditolak", named("proposals.rejected")[0]],
  ] as const;
  const pending = named("proposals.pending")[0];
  const estimate = named("procurement.estimated_cost_idr")[0];
  const ordered =
    plan?.lines.filter((line) => Number(line.quantity ?? 0) > 0) ?? [];
  return (
    <section className="procurement-panel">
      <h2>
        <ShoppingCartIcon size={20} aria-hidden="true" />
        Pengadaan
      </h2>
      <div className="finance">
        {plan ? (
          <>
            <BudgetSummary plan={plan} itemName={itemName} />
            {plan.budget_idr > 0 && plan.remaining_budget_idr === 0 && (
              <p>Rencana ini memakai seluruh anggaran.</p>
            )}
            {ordered.length > 0 && (
              <details className="disclosure">
                <summary>{ordered.length} bahan diusulkan</summary>
                <ul className="order-list">
                  {ordered.map((line) => (
                    <li key={line.item_id}>
                      <IngredientThumb
                        name={itemName(line.item_id)}
                        size={24}
                      />
                      <span>{itemName(line.item_id)}</span>
                      <strong>{quantity(line.quantity, line.unit)}</strong>
                    </li>
                  ))}
                </ul>
              </details>
            )}
          </>
        ) : (
          <p>
            {typeof estimate?.provenance.plan_id === "string"
              ? "Rencana pengadaan tersimpan tidak dapat dimuat. Muat ulang untuk mencoba lagi."
              : noteLabel(
                  estimate?.limitations[0] ??
                    "No current-revision procurement plan in the requested period.",
                )}
          </p>
        )}
      </div>
      <div className="decision">
        <p className="lead">
          {!pending || pending.status !== "available"
            ? "Status proposal tidak tersedia"
            : isPositive(pending)
              ? `${metricText(pending)} proposal menunggu keputusan`
              : "Tidak ada proposal yang menunggu"}
        </p>
        {decided.some(([, metric]) => metric?.status === "available") && (
          <p>
            {decided
              .map(
                ([label, metric]) =>
                  `${metric ? metricText(metric) : "Tidak tersedia"} ${label}`,
              )
              .join(", ")}
          </p>
        )}
        <Link href="/procurement" className="button">
          {canWrite ? "Tinjau proposal" : "Lihat proposal"}
          <ArrowRightIcon size={18} aria-hidden="true" />
        </Link>
      </div>
    </section>
  );
}
