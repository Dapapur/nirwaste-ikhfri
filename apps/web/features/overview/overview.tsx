"use client";

import Link from "next/link";
import { useCallback, useEffect, useRef, useState } from "react";
import { ApiError, request, type Item } from "@/app/lib/api";
import type { Plan } from "@/features/analysis/types";
import { DemandPanel } from "@/features/overview/demand-panel";
import {
  MetricsDetail,
  metricText,
  type Metric,
} from "@/features/overview/metrics-detail";
import { BudgetSummary } from "@/features/procurement/budget-summary";
import { DataTable, num } from "@/components/shared/data-table";
import { Empty, ErrorNotice, FormField } from "@/components/shared/forms";
import { StockBar } from "@/components/shared/stock";
import { endpoint, formatDate, quantity } from "@/lib/format";
import { noteLabel, provenanceLabel, wasteSourceLabel } from "@/lib/labels";

type MetricsResponse = {
  period: { from: string; to: string };
  operational_cutoff: { date: string; timezone: string };
  limitations: string[];
  metrics: Metric[];
};

const isPositive = (metric: Metric) =>
  metric.status === "available" && Number(metric.value) > 0;

export function Overview({
  locationId,
  items,
  canWrite,
  initialFrom,
  initialTo,
}: {
  locationId: string;
  items: Item[];
  canWrite: boolean;
  initialFrom: string;
  initialTo: string;
}) {
  const [from, setFrom] = useState(initialFrom);
  const [to, setTo] = useState(initialTo);
  const [itemId, setItemId] = useState("");
  const [chartItem, setChartItem] = useState("");
  const [provenance, setProvenance] = useState("all");
  const [data, setData] = useState<MetricsResponse | null>(null);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);
  const [budgetPlan, setBudgetPlan] = useState<Plan | null>(null);
  const sequence = useRef(0);

  const load = useCallback(async () => {
    if (!from || !to) return;
    const current = ++sequence.current;
    setLoading(true);
    setError("");
    const query = new URLSearchParams({ from, to });
    if (provenance !== "all") query.set("provenance", provenance);
    if (itemId) query.append("item_ids", itemId);
    else for (const item of items) query.append("item_ids", item.item_id);
    try {
      const result = await request<MetricsResponse>(
        `${endpoint(locationId, "metrics")}?${query}`,
      );
      const planId = result.metrics.find(
        (metric) =>
          metric.name === "procurement.estimated_cost_idr" &&
          typeof metric.provenance.plan_id === "string",
      )?.provenance.plan_id;
      const plan =
        typeof planId === "string"
          ? await request<Plan>(
              endpoint(
                locationId,
                "procurement-plans/" + encodeURIComponent(planId),
              ),
            ).catch(() => null)
          : null;
      if (current === sequence.current) {
        setData(result);
        setBudgetPlan(plan);
      }
    } catch (cause) {
      if (current === sequence.current) {
        setData(null);
        setError(
          cause instanceof ApiError && cause.status === 401
            ? "Sesi berakhir. Muat ulang untuk masuk kembali."
            : cause instanceof Error
              ? cause.message
              : "Ringkasan belum dapat dimuat.",
        );
      }
    } finally {
      if (current === sequence.current) setLoading(false);
    }
  }, [locationId, items, from, to, provenance, itemId]);

  useEffect(() => {
    const task = window.setTimeout(() => void load(), 0);
    return () => window.clearTimeout(task);
  }, [load]);

  const metrics = data?.metrics ?? [];
  const named = (name: string, item?: string) =>
    metrics.filter(
      (metric) =>
        metric.name === name && (item === undefined || metric.item_id === item),
    );
  const itemName = (id?: string) =>
    items.find((item) => item.item_id === id)?.name ?? "Seluruh lokasi";
  const shownItems = items.filter((item) => !itemId || item.item_id === itemId);
  const selectedItem =
    itemId ||
    chartItem ||
    named("risk.projected_expiry").find(isPositive)?.item_id ||
    items[0]?.item_id ||
    "";
  const forecastId = named("forecast.demand", selectedItem)[0]?.provenance
    .forecast_id;
  const risks = named("risk.projected_expiry");
  const projected = risks.filter(isPositive);
  const pending = named("proposals.pending");
  // Bars only compare quantities that share a unit.
  const scaleFor = (unit: string) =>
    Math.max(
      0,
      ...named("inventory.physical")
        .filter((metric) => metric.unit === unit)
        .map((metric) => Number(metric.value)),
    );

  return (
    <>
      <form
        className="filters"
        onSubmit={(event) => {
          event.preventDefault();
          void load();
        }}
      >
        <FormField label="Dari">
          <input
            type="date"
            value={from}
            max={to}
            required
            onChange={(event) => setFrom(event.target.value)}
          />
        </FormField>
        <FormField label="Sampai">
          <input
            type="date"
            value={to}
            min={from}
            required
            onChange={(event) => setTo(event.target.value)}
          />
        </FormField>
        <FormField label="Bahan">
          <select
            value={itemId}
            onChange={(event) => setItemId(event.target.value)}
          >
            <option value="">Semua bahan</option>
            {items.map((item) => (
              <option key={item.item_id} value={item.item_id}>
                {item.name}
              </option>
            ))}
          </select>
        </FormField>
        <FormField label="Asal data">
          <select
            value={provenance}
            onChange={(event) => setProvenance(event.target.value)}
          >
            <option value="all">Semua asal</option>
            <option value="observed">Teramati</option>
            <option value="synthetic">Simulasi</option>
            <option value="derived">Turunan</option>
          </select>
        </FormField>
        <button className="button secondary" disabled={loading}>
          {loading ? "Memuat…" : "Muat ulang"}
        </button>
      </form>
      <ErrorNotice error={error} />
      {!data && loading && (
        <p className="muted" role="status">
          Memuat kondisi persediaan…
        </p>
      )}
      {data && (
        <div aria-busy={loading}>
          <p className="lede">
            {projected.length > 0 ? (
              <>
                {projected.map((metric, index) => (
                  <span key={`${metric.item_id}-${index}`}>
                    {index > 0 && ", "}
                    <strong>{metricText(metric)}</strong>{" "}
                    {itemName(metric.item_id)}
                  </span>
                ))}{" "}
                diproyeksikan melewati batas pakai dalam{" "}
                {projected[0].period.horizon_days} hari.
              </>
            ) : risks.length > 0 &&
              risks.every((metric) => metric.status === "available") ? (
              "Tidak ada bahan yang diproyeksikan melewati batas pakai."
            ) : (
              "Proyeksi kedaluwarsa belum tersedia untuk data saat ini."
            )}
          </p>
          <div className="overview-top">
            <section className="sheet">
              <div className="section-head">
                <h2>Kondisi persediaan</h2>
                <Link href="/inventory" className="text-link small">
                  Lihat batch
                </Link>
                <p>
                  Posisi {formatDate(data.operational_cutoff.date)}. Pilih nama
                  bahan untuk mengganti grafik permintaan.
                </p>
              </div>
              {shownItems.length ? (
                <>
                  <DataTable
                    caption="Kondisi persediaan per bahan"
                    headers={[
                      "Bahan",
                      num("Layak pakai"),
                      num("Fisik"),
                      num("Kedaluwarsa besok"),
                      num("Proyeksi kedaluwarsa"),
                    ]}
                  >
                    {shownItems.map((item) => {
                      const physical = named(
                        "inventory.physical",
                        item.item_id,
                      )[0];
                      return (
                        <tr key={item.item_id}>
                          <th scope="row">
                            <div className="ledger-name">
                              <button
                                type="button"
                                className="link-button"
                                aria-pressed={item.item_id === selectedItem}
                                onClick={() => setChartItem(item.item_id)}
                              >
                                {item.name}
                              </button>
                              <StockBar
                                physical={physical?.value}
                                usable={
                                  named("inventory.usable", item.item_id)[0]
                                    ?.value
                                }
                                scale={scaleFor(physical?.unit ?? item.unit)}
                              />
                            </div>
                          </th>
                          {[
                            "inventory.usable",
                            "inventory.physical",
                            "inventory.expiring",
                            "risk.projected_expiry",
                          ].map((name) => {
                            const entries = named(name, item.item_id);
                            return (
                              <td key={name} className="num">
                                {entries.length
                                  ? entries.map((metric, index) => (
                                      <div
                                        key={index}
                                        className={
                                          name !== "inventory.usable" &&
                                          name !== "inventory.physical" &&
                                          isPositive(metric)
                                            ? "risk-text"
                                            : undefined
                                        }
                                      >
                                        {metricText(metric)}
                                        {entries.length > 1 && (
                                          <small>
                                            {provenanceLabel(
                                              metric.provenance.kind,
                                            )}
                                          </small>
                                        )}
                                      </div>
                                    ))
                                  : "Tidak tersedia"}
                              </td>
                            );
                          })}
                        </tr>
                      );
                    })}
                  </DataTable>
                  <div className="legend">
                    <span>
                      <i className="key-solid" /> Layak pakai
                    </span>
                    <span>
                      <i className="key-hatch" /> Ada, tetapi tidak layak pakai
                    </span>
                  </div>
                </>
              ) : (
                <Empty>
                  Belum ada bahan. Tambahkan bahan melalui Data master di
                  halaman Persediaan.
                </Empty>
              )}
            </section>
            <aside
              className="decision on-deep"
              aria-label="Keputusan pengadaan"
            >
              <div className="pending">
                <strong>
                  {pending[0] ? metricText(pending[0]) : "Tidak tersedia"}
                </strong>
                proposal menunggu keputusan
              </div>
              {budgetPlan ? (
                <>
                  <BudgetSummary plan={budgetPlan} />
                  <ul className="plain-list">
                    {budgetPlan.lines
                      .filter((line) => Number(line.quantity ?? 0) > 0)
                      .map((line) => (
                        <li key={line.item_id}>
                          <span>{itemName(line.item_id)}</span>
                          <strong>{quantity(line.quantity, line.unit)}</strong>
                        </li>
                      ))}
                  </ul>
                </>
              ) : (
                <div className="budget">
                  <p>
                    {noteLabel(
                      named("procurement.estimated_cost_idr")[0]
                        ?.limitations[0] ??
                        "No current-revision procurement plan in the requested period.",
                    )}
                  </p>
                </div>
              )}
              <Link href="/procurement" className="button on-deep">
                {canWrite ? "Tinjau proposal" : "Lihat proposal"}
              </Link>
            </aside>
          </div>
          <div className="overview-lower">
            {selectedItem && (
              <DemandPanel
                key={`${selectedItem}:${data.period.from}:${data.period.to}:${provenance}:${forecastId ?? "none"}`}
                locationId={locationId}
                selectedItem={selectedItem}
                itemName={itemName(selectedItem)}
                from={data.period.from}
                to={data.period.to}
                provenance={provenance}
                forecastId={typeof forecastId === "string" ? forecastId : null}
              />
            )}
            <section className="block">
              <div className="section-head">
                <h2>Limbah tercatat</h2>
                <Link href="/waste" className="text-link small">
                  Buka catatan
                </Link>
                <p>
                  {formatDate(data.period.from)} sampai{" "}
                  {formatDate(data.period.to)}, terpisah dari proyeksi.
                </p>
              </div>
              <ul className="plain-list">
                {named("waste.recorded").map((metric, index) => (
                  <li key={index}>
                    <span>
                      {itemName(metric.item_id)}
                      <small>{wasteSourceLabel(metric.provenance)}</small>
                    </span>
                    <strong>{metricText(metric)}</strong>
                  </li>
                ))}
              </ul>
              {!named("waste.recorded").length && (
                <Empty>Belum ada catatan pembuangan pada periode ini.</Empty>
              )}
            </section>
          </div>
          <MetricsDetail
            metrics={metrics}
            items={items}
            limitations={data.limitations}
          />
        </div>
      )}
    </>
  );
}
