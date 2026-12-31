import Link from "next/link";
import { ArrowRightIcon } from "@phosphor-icons/react";
import type { Batch, Item } from "@/app/lib/api";
import { ShelfAxis, ShelfTimeline } from "@/components/charts/shelf-timeline";
import type { Risk } from "@/features/analysis/types";
import { DemandPanel } from "@/features/inventory/demand-panel";
import { SummaryStrip } from "@/features/inventory/summary-strip";
import {
  isPositive,
  metricText,
  type Metric,
  type MetricsResponse,
  type Named,
} from "@/features/metrics/metrics";
import { quantity } from "@/lib/format";
import { wasteSourceLabel } from "@/lib/labels";

const text = (entries: Metric[]) =>
  entries.length ? entries.map(metricText).join(" dan ") : "Tidak tersedia";

/** Stock, risk, shelf life and demand of one ingredient. */
export function ItemCondition({
  locationId,
  item,
  batches,
  data,
  risk,
  named,
  provenance,
  onOpenBatches,
}: {
  locationId: string;
  item: Item;
  /** Null while the batches of this ingredient are loading. */
  batches: Batch[] | null;
  data: MetricsResponse;
  risk: Risk | null;
  named: Named;
  provenance: string;
  onOpenBatches: () => void;
}) {
  const of = (name: string) => named(name, item.item_id);
  const forecastId = of("forecast.demand")[0]?.provenance.forecast_id;
  const unmet = risk?.items.find((row) => row.item_id === item.item_id);
  const waste = of("waste.recorded");
  // Without a known balance, no batch does not mean no stock.
  const balance = of("inventory.physical").some(
    (metric) => metric.status === "available",
  );
  return (
    <div className="band item-view">
      <SummaryStrip selectedItem={item.item_id} named={named} />
      <div className="aside">
        <section className="shelf-panel">
          <h2>Sisa masa pakai</h2>
          {!batches ? (
            <p role="status">Memuat batch…</p>
          ) : !balance && !batches.length ? (
            <p>Batch tidak tersedia</p>
          ) : (
            <>
              <ShelfAxis />
              <ShelfTimeline
                label={`Sisa masa pakai batch ${item.name}`}
                batches={batches}
                today={data.operational_cutoff.date}
              />
            </>
          )}
          <button type="button" className="more" onClick={onOpenBatches}>
            Kelola batch
            <ArrowRightIcon size={16} aria-hidden="true" />
          </button>
        </section>
        <section className="surface item-facts">
          <h2>Rincian stok dan risiko</h2>
          <dl className="rows">
            <div>
              <dt>Stok fisik</dt>
              <dd>{text(of("inventory.physical"))}</dd>
            </div>
            <div>
              <dt>Sudah kedaluwarsa</dt>
              <dd
                className={
                  of("inventory.expired").some(isPositive)
                    ? "danger-text"
                    : undefined
                }
              >
                {text(of("inventory.expired"))}
              </dd>
            </div>
            <div>
              <dt>Kedaluwarsa besok</dt>
              <dd
                className={
                  of("inventory.expiring").some(isPositive)
                    ? "danger-text"
                    : undefined
                }
              >
                {text(of("inventory.expiring"))}
              </dd>
            </div>
            <div>
              <dt>Permintaan tak terpenuhi</dt>
              <dd>{quantity(unmet?.unmet_qty, unmet?.unit)}</dd>
            </div>
            <div>
              <dt>Limbah tercatat</dt>
              <dd>
                {waste.length
                  ? waste.map((metric, index) => (
                      <span key={index}>
                        {isPositive(metric) && metricText(metric)}
                        <small>{wasteSourceLabel(metric.provenance)}</small>
                      </span>
                    ))
                  : "Tidak tersedia"}
              </dd>
            </div>
          </dl>
          <Link className="more" href="/forecast">
            Periksa risiko
            <ArrowRightIcon size={16} aria-hidden="true" />
          </Link>
        </section>
      </div>
      <DemandPanel
        key={`${item.item_id}:${data.period.from}:${data.period.to}:${provenance}:${forecastId ?? "none"}`}
        locationId={locationId}
        selectedItem={item.item_id}
        itemName={item.name}
        from={data.period.from}
        to={data.period.to}
        provenance={provenance}
        forecastId={typeof forecastId === "string" ? forecastId : null}
      />
    </div>
  );
}
