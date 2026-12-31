import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, request, type Item } from "@/app/lib/api";
import type { Plan, Risk } from "@/features/analysis/types";
import type { MetricsFilterValue } from "@/features/metrics/metrics-filter";
import type { MetricsResponse, Named } from "@/features/metrics/metrics";
import { endpoint } from "@/lib/format";

type Loaded = {
  data: MetricsResponse;
  risk: Risk | null;
  plan: Plan | null;
};

/**
 * Server metrics for every ingredient of the location, with the saved risk
 * report and, on request, the procurement plan they were taken from. Evidence
 * that fails to load stays null and must be shown as unavailable.
 */
export function useLocationMetrics({
  locationId,
  items,
  from: initialFrom,
  to: initialTo,
  withPlan = false,
}: {
  locationId: string;
  items: Item[];
  from: string;
  to: string;
  withPlan?: boolean;
}) {
  const [filter, setFilter] = useState<MetricsFilterValue>({
    from: initialFrom,
    to: initialTo,
    provenance: "all",
  });
  const { from, to, provenance } = filter;
  const [loaded, setLoaded] = useState<Loaded | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const sequence = useRef(0);

  const reload = useCallback(async () => {
    if (!from || !to) return;
    const current = ++sequence.current;
    setLoading(true);
    setError("");
    const query = new URLSearchParams({ from, to });
    if (provenance !== "all") query.set("provenance", provenance);
    for (const item of items) query.append("item_ids", item.item_id);
    try {
      const data = await request<MetricsResponse>(
        `${endpoint(locationId, "metrics")}?${query}`,
      );
      const linked = <T>(metric: string, key: string, path: string) => {
        const id = data.metrics.find(
          (row) =>
            row.name === metric && typeof row.provenance[key] === "string",
        )?.provenance[key];
        return typeof id === "string"
          ? request<T>(
              endpoint(locationId, `${path}/${encodeURIComponent(id)}`),
            ).catch(() => null)
          : null;
      };
      const [risk, plan] = await Promise.all([
        linked<Risk>("risk.projected_expiry", "risk_report_id", "risk-reports"),
        withPlan
          ? linked<Plan>(
              "procurement.estimated_cost_idr",
              "plan_id",
              "procurement-plans",
            )
          : null,
      ]);
      if (current === sequence.current) setLoaded({ data, risk, plan });
    } catch (cause) {
      if (current === sequence.current) {
        setLoaded(null);
        setError(
          cause instanceof ApiError && cause.status === 401
            ? "Sesi berakhir. Muat ulang untuk masuk kembali."
            : cause instanceof Error
              ? cause.message
              : "Metrik belum dapat dimuat.",
        );
      }
    } finally {
      if (current === sequence.current) setLoading(false);
    }
  }, [locationId, items, from, to, provenance, withPlan]);

  useEffect(() => {
    const task = window.setTimeout(() => void reload(), 0);
    return () => window.clearTimeout(task);
  }, [reload]);

  const named: Named = (name, itemId) =>
    (loaded?.data.metrics ?? []).filter(
      (metric) =>
        metric.name === name &&
        (itemId === undefined || metric.item_id === itemId),
    );
  return {
    filter,
    setFilter,
    data: loaded?.data ?? null,
    risk: loaded?.risk ?? null,
    plan: loaded?.plan ?? null,
    error,
    loading,
    reload,
    named,
  };
}
