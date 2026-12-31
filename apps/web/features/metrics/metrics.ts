import { money, quantity } from "@/lib/format";

export type Metric = {
  name: string;
  value: string | number | null;
  status: "available" | "unavailable";
  unit: string;
  item_id?: string;
  period: Record<string, string>;
  provenance: Record<string, string | number | boolean | null>;
  coverage: Record<string, number>;
  limitations: string[];
};
export type MetricsResponse = {
  period: { from: string; to: string };
  operational_cutoff: { date: string; timezone: string };
  limitations: string[];
  metrics: Metric[];
};
/** Metrics by name, optionally for one ingredient. */
export type Named = (name: string, itemId?: string) => Metric[];

export const isKnown = (metric?: Metric): metric is Metric =>
  metric?.status === "available";
export const isPositive = (metric: Metric) =>
  isKnown(metric) && Number(metric.value) > 0;

export function metricText(metric: Metric) {
  if (metric.value === null || metric.status !== "available")
    return "Tidak tersedia";
  if (metric.unit === "IDR") return money(Number(metric.value));
  return quantity(
    metric.value,
    ["proposals", "decisions"].includes(metric.unit) ? undefined : metric.unit,
  );
}
