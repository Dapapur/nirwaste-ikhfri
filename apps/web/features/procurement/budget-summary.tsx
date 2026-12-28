import { money } from "@/lib/format";

export function BudgetSummary({
  plan,
}: {
  plan: {
    budget_idr: number;
    total_cost_idr: number;
    remaining_budget_idr: number;
  };
}) {
  const used =
    plan.budget_idr > 0
      ? Math.min(100, (plan.total_cost_idr / plan.budget_idr) * 100)
      : 0;
  return (
    <div className="budget">
      <p>Estimasi biaya</p>
      <span className="budget-figure">{money(plan.total_cost_idr)}</span>
      <div className="budget-track" aria-hidden="true">
        <i style={{ width: `${used}%` }} />
      </div>
      <p>
        <span>Anggaran {money(plan.budget_idr)}</span>
        <span>Sisa {money(plan.remaining_budget_idr)}</span>
      </p>
    </div>
  );
}
