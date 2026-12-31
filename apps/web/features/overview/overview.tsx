"use client";

import type { Item } from "@/app/lib/api";
import { PageHeader } from "@/components/layout/page-header";
import { ErrorNotice } from "@/components/shared/forms";
import { MetricsDetail } from "@/features/metrics/metrics-detail";
import { MetricsFilter } from "@/features/metrics/metrics-filter";
import { useLocationMetrics } from "@/features/metrics/use-location-metrics";
import { readConditions } from "@/features/overview/conditions";
import { Priorities } from "@/features/overview/priorities";
import { ProcurementPanel } from "@/features/overview/procurement-panel";
import { StatusBand } from "@/features/overview/status-band";
import { StockSummary } from "@/features/overview/stock-summary";
import { WasteSummary } from "@/features/overview/waste-summary";

/** What is happening across the location, and what needs a person today. */
export function Overview({
  locationId,
  items,
  canWrite,
  initialFrom,
  initialTo,
  onSelectItem,
}: {
  locationId: string;
  items: Item[];
  canWrite: boolean;
  initialFrom: string;
  initialTo: string;
  onSelectItem: (itemId: string) => void;
}) {
  const { filter, setFilter, data, risk, plan, error, loading, reload, named } =
    useLocationMetrics({
      locationId,
      items,
      from: initialFrom,
      to: initialTo,
      withPlan: true,
    });
  const conditions = readConditions(items, named, risk);

  return (
    <>
      <PageHeader title="Ringkasan">
        <MetricsFilter
          value={filter}
          loading={loading}
          onChange={setFilter}
          onReload={() => void reload()}
        />
      </PageHeader>
      {error && (
        <div className="band">
          <ErrorNotice error={error} />
        </div>
      )}
      {!data && loading && (
        <p className="band muted" role="status">
          Memuat kondisi lokasi…
        </p>
      )}
      {data && (
        <div aria-busy={loading}>
          <div className="band overview">
            <StatusBand
              items={items}
              conditions={conditions}
              data={data}
              risk={named("risk.projected_expiry")[0]}
              demand={named("demand.total")}
            />
            <Priorities
              items={items}
              conditions={conditions}
              named={named}
              canWrite={canWrite}
              onSelect={onSelectItem}
            />
            <ProcurementPanel
              named={named}
              plan={plan}
              canWrite={canWrite}
              itemName={(id) =>
                items.find((item) => item.item_id === id)?.name ??
                "Bahan tidak dikenal"
              }
            />
            <StockSummary items={items} named={named} onSelect={onSelectItem} />
            <WasteSummary items={items} named={named} period={data.period} />
          </div>
          <div className="band">
            <MetricsDetail
              metrics={data.metrics}
              items={items}
              limitations={data.limitations}
            />
          </div>
        </div>
      )}
    </>
  );
}
