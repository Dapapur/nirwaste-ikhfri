import type { Item } from "@/app/lib/api";
import type { Risk } from "@/features/analysis/types";
import {
  isKnown,
  isPositive,
  metricText,
  type Named,
} from "@/features/metrics/metrics";
import { quantity } from "@/lib/format";

export type ConditionKey = "expired" | "expiring" | "projected" | "shortage";
export type Condition = {
  key: ConditionKey;
  /** Ingredients for which the server gave a value. */
  known: number;
  flagged: { item: Item; amounts: string[] }[];
};

const METRICS = {
  expired: "inventory.expired",
  expiring: "inventory.expiring",
  projected: "risk.projected_expiry",
} as const;

/**
 * Which ingredients the server reports a positive quantity for, per condition.
 * Quantities are never added up: ingredients differ in unit and meaning.
 */
export function readConditions(
  items: Item[],
  named: Named,
  risk: Risk | null,
): Condition[] {
  const fromMetrics = (["expired", "expiring", "projected"] as const).map(
    (key) => {
      const rows = items.map((item) => ({
        item,
        entries: named(METRICS[key], item.item_id),
      }));
      return {
        key,
        known: rows.filter((row) => row.entries.some(isKnown)).length,
        flagged: rows
          .map(({ item, entries }) => ({
            item,
            amounts: entries.filter(isPositive).map(metricText),
          }))
          .filter((row) => row.amounts.length),
      };
    },
  );
  const unmet = items.map((item) => ({
    item,
    row: risk?.items.find((entry) => entry.item_id === item.item_id),
  }));
  return [
    ...fromMetrics,
    {
      key: "shortage",
      known: unmet.filter(({ row }) => row && row.unmet_qty !== null).length,
      flagged: unmet.flatMap(({ item, row }) =>
        row && Number(row.unmet_qty ?? 0) > 0
          ? [{ item, amounts: [quantity(row.unmet_qty, row.unit)] }]
          : [],
      ),
    },
  ];
}
