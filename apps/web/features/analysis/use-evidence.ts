import { useCallback, useEffect, useRef, useState } from "react";
import {
  request,
  type DemandRecord,
  type Item,
  type Page,
} from "@/app/lib/api";
import type { ActualWaste, Forecast, Risk } from "@/features/analysis/types";
import { todayJakarta } from "@/lib/format";

type EvidenceIds = { forecast_id: string; risk_id: string };
type Metrics = { metrics: (ActualWaste[number] & { name: string })[] };

const daysBefore = (date: string, days: number) => {
  const start = new Date(`${date}T00:00:00Z`);
  start.setUTCDate(start.getUTCDate() - days);
  return start.toISOString().slice(0, 10);
};
const storageKey = (locationId: string) => `nirwaste-analysis-${locationId}`;

function storedIds(locationId: string): EvidenceIds | null {
  try {
    const value = JSON.parse(
      sessionStorage.getItem(storageKey(locationId)) ?? "null",
    ) as Partial<EvidenceIds> | null;
    return value?.forecast_id && value.risk_id
      ? { forecast_id: value.forecast_id, risk_id: value.risk_id }
      : null;
  } catch {
    return null;
  }
}

/**
 * Loads persisted forecast and risk evidence. On entry it restores the analysis
 * from this browser session, then falls back to the current-revision reports.
 */
export function useEvidence(locationId: string, items: Item[]) {
  const base = `/api/v1/locations/${encodeURIComponent(locationId)}`;
  const [forecast, setForecast] = useState<Forecast | null>(null);
  const [risk, setRisk] = useState<Risk | null>(null);
  const [historical, setHistorical] = useState<DemandRecord[]>([]);
  const [actualWaste, setActualWaste] = useState<ActualWaste>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const version = useRef(0);

  const loadMetrics = useCallback(
    (itemIds: string[]) => {
      const today = todayJakarta();
      const query = new URLSearchParams({
        from: daysBefore(today, 30),
        to: today,
      });
      for (const itemId of itemIds) query.append("item_ids", itemId);
      return request<Metrics>(`${base}/metrics?${query}`);
    },
    [base],
  );

  const fetchHistory = useCallback(
    async (itemIds: string[], cutoff: string) => {
      const pages = await Promise.all(
        itemIds.map(async (itemId) => {
          const records: DemandRecord[] = [];
          let cursor: string | null = null;
          do {
            const query = new URLSearchParams({
              item_id: itemId,
              from: daysBefore(cutoff, 180),
              to: cutoff,
              limit: "100",
            });
            if (cursor) query.set("cursor", cursor);
            const page = await request<Page<DemandRecord>>(
              `${base}/demand?${query}`,
            );
            records.push(...page.items.filter((row) => row.period < cutoff));
            cursor = page.next_cursor;
          } while (cursor);
          return records;
        }),
      );
      return pages
        .flat()
        .sort(
          (a, b) =>
            a.period.localeCompare(b.period) ||
            a.item_id.localeCompare(b.item_id),
        );
    },
    [base],
  );

  const fetchEvidence = useCallback(
    async (forecastId: string, riskId: string) => {
      const [loadedForecast, loadedRisk] = await Promise.all([
        forecastId
          ? request<Forecast>(
              `${base}/forecasts/${encodeURIComponent(forecastId)}`,
            )
          : null,
        riskId
          ? request<Risk>(`${base}/risk-reports/${encodeURIComponent(riskId)}`)
          : null,
      ]);
      const itemIds = loadedForecast?.items.map((row) => row.item_id) ?? [];
      const [history, metrics] = loadedForecast
        ? await Promise.all([
            fetchHistory(itemIds, loadedForecast.cutoff),
            loadMetrics(itemIds),
          ])
        : [[], { metrics: [] }];
      return { loadedForecast, loadedRisk, history, metrics };
    },
    [base, fetchHistory, loadMetrics],
  );

  const load = useCallback(
    async (forecastId: string, riskId: string) => {
      const current = ++version.current;
      setLoading(true);
      setError("");
      try {
        if (!forecastId.trim() && !riskId.trim())
          throw new Error("Masukkan ID prediksi atau ID laporan risiko.");
        const evidence = await fetchEvidence(forecastId.trim(), riskId.trim());
        if (current !== version.current) return false;
        setForecast(evidence.loadedForecast);
        setRisk(evidence.loadedRisk);
        setHistorical(evidence.history);
        setActualWaste(
          evidence.metrics.metrics.filter(
            (metric) => metric.name === "waste.recorded",
          ),
        );
        if (evidence.loadedForecast && evidence.loadedRisk)
          sessionStorage.setItem(
            storageKey(locationId),
            JSON.stringify({
              forecast_id: evidence.loadedForecast.forecast_id,
              risk_id: evidence.loadedRisk.risk_report_id,
            }),
          );
        return true;
      } catch (cause) {
        if (current === version.current)
          setError(
            cause instanceof Error ? cause.message : "Bukti gagal dimuat.",
          );
        return false;
      } finally {
        if (current === version.current) setLoading(false);
      }
    },
    [fetchEvidence, locationId],
  );

  useEffect(() => {
    if (!items.length) {
      const task = window.setTimeout(() => setLoading(false), 0);
      return () => window.clearTimeout(task);
    }
    const task = window.setTimeout(async () => {
      const saved = storedIds(locationId);
      if (saved && (await load(saved.forecast_id, saved.risk_id))) return;
      const current = ++version.current;
      setLoading(true);
      setError("");
      try {
        const { metrics } = await loadMetrics(items.map((i) => i.item_id));
        if (current !== version.current) return;
        const id = (name: string, key: string) =>
          metrics.find(
            (metric) => metric.name === name && metric.provenance[key],
          )?.provenance[key] ?? "";
        const forecastId = id("forecast.demand", "forecast_id");
        const riskId = id("risk.projected_expiry", "risk_report_id");
        if (forecastId || riskId) await load(forecastId, riskId);
        else setLoading(false);
      } catch (cause) {
        if (current !== version.current) return;
        setError(
          cause instanceof Error ? cause.message : "Bukti gagal dimuat.",
        );
        setLoading(false);
      }
    }, 0);
    return () => {
      window.clearTimeout(task);
      version.current += 1;
    };
  }, [items, load, loadMetrics, locationId]);

  return { forecast, risk, historical, actualWaste, loading, error, load };
}
