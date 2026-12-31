import { StackedBar } from "@/components/charts/stacked-bar";
import type { PlanLine } from "@/features/analysis/types";
import { money, quantity } from "@/lib/format";

/** Estimated cost against the operator's budget, one segment per ingredient. */
export function BudgetSummary({
  plan,
  itemName,
}: {
  plan: {
    budget_idr: number;
    total_cost_idr: number;
    remaining_budget_idr: number;
    lines?: PlanLine[];
  };
  itemName?: (id: string) => string;
}) {
  const lines = (plan.lines ?? []).filter((line) => line.cost_idr > 0);
  return (
    <div className="budget">
      <p>Estimasi biaya, bukan pengeluaran</p>
      <span className="figure">{money(plan.total_cost_idr)}</span>
      <div className="budget-track">
        <StackedBar
          label={`Estimasi ${money(plan.total_cost_idr)} dari anggaran ${money(plan.budget_idr)}`}
          total={plan.budget_idr}
          segments={
            lines.length && itemName
              ? lines.map((line) => ({
                  key: line.item_id,
                  value: line.cost_idr,
                  tone: "plan",
                  reading: {
                    title: itemName(line.item_id),
                    rows: [
                      { value: money(line.cost_idr), label: "estimasi biaya" },
                      {
                        value: quantity(line.quantity, line.unit),
                        label: "diusulkan",
                      },
                    ],
                  },
                }))
              : [
                  {
                    key: "total",
                    value: plan.total_cost_idr,
                    tone: "plan",
                    reading: {
                      title: "Estimasi biaya",
                      rows: [{ value: money(plan.total_cost_idr) }],
                    },
                  },
                ]
          }
        />
      </div>
      <dl className="rows">
        <div>
          <dt>Anggaran</dt>
          <dd>{money(plan.budget_idr)}</dd>
        </div>
        <div>
          <dt>Sisa anggaran</dt>
          <dd>{money(plan.remaining_budget_idr)}</dd>
        </div>
      </dl>
    </div>
  );
}
