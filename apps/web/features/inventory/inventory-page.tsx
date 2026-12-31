import { useState } from "react";
import { PageHeader } from "@/components/layout/page-header";
import { Empty, ErrorNotice } from "@/components/shared/forms";
import { Tabs } from "@/components/shared/tabs";
import { InboundPanel } from "@/features/inbound/inbound-panel";
import { AllItems } from "@/features/inventory/all-items";
import { ItemCondition } from "@/features/inventory/item-condition";
import { StockPanel } from "@/features/inventory/stock-panel";
import { MasterDataPanel } from "@/features/master-data/master-data-panel";
import { ItemPicker } from "@/features/master-data/selectors";
import { isPositive } from "@/features/metrics/metrics";
import { MetricsFilter } from "@/features/metrics/metrics-filter";
import { useLocationMetrics } from "@/features/metrics/use-location-metrics";
import type {
  SharedPage,
  WorkspaceContextValue,
} from "@/features/workspace/types";

type Tab = "condition" | "batches" | "all" | "inbound" | "master";

export function InventoryPage(
  props: SharedPage &
    Pick<
      WorkspaceContextValue,
      "selectedLocation" | "from" | "to" | "pageLoading" | "pageError"
    >,
) {
  const { items, sources, selectedItem, setSelectedItem, pageLoading } = props;
  const [tab, setTab] = useState<Tab>("condition");
  const { filter, setFilter, data, risk, error, loading, reload, named } =
    useLocationMetrics({
      locationId: props.selectedLocation,
      items,
      from: props.from,
      to: props.to,
    });
  const item = items.find((entry) => entry.item_id === selectedItem);
  const kinds = new Map(sources.map((row) => [row.source_id, row.kind]));
  // The workspace briefly holds the previous ingredient's batches.
  const own = props.batches.filter((batch) => batch.item_id === selectedItem);
  const settled = !pageLoading || own.length > 0;
  const analytical = tab === "condition" || tab === "all";

  return (
    <>
      <PageHeader title="Persediaan" />
      <Tabs
        id="inventory"
        label="Bagian persediaan"
        value={tab}
        onChange={setTab}
        options={[
          ["condition", "Kondisi bahan"],
          ["batches", "Batch"],
          ["inbound", "Barang masuk"],
          ["all", "Semua bahan"],
          ["master", "Data master"],
        ]}
      >
        {items.length > 0 && (
          <div className="band picker-band">
            {tab !== "all" && (
              <ItemPicker
                items={items}
                value={selectedItem}
                onChange={setSelectedItem}
                flagged={items
                  .filter((entry) =>
                    named("risk.projected_expiry", entry.item_id).some(
                      isPositive,
                    ),
                  )
                  .map((entry) => entry.item_id)}
              />
            )}
            {analytical && (
              <MetricsFilter
                value={filter}
                loading={loading}
                onChange={setFilter}
                onReload={() => void reload()}
              />
            )}
          </div>
        )}
        {analytical && error && (
          <div className="band">
            <ErrorNotice error={error} />
          </div>
        )}
        {analytical && !data && (loading || pageLoading) && (
          <p className="band muted" role="status">
            Memuat kondisi persediaan…
          </p>
        )}
        {analytical &&
          data &&
          !items.length &&
          !pageLoading &&
          !props.pageError && (
            <div className="band">
              <Empty>
                Belum ada bahan. Buka Data master untuk menambahkan bahan
                pertama.
              </Empty>
            </div>
          )}
        {tab === "condition" && data && item && (
          <div aria-busy={loading}>
            <ItemCondition
              locationId={props.selectedLocation}
              item={item}
              batches={
                settled
                  ? own.filter(
                      (batch) =>
                        filter.provenance === "all" ||
                        kinds.get(batch.source_id) === filter.provenance,
                    )
                  : null
              }
              data={data}
              risk={risk}
              named={named}
              provenance={filter.provenance}
              onOpenBatches={() => setTab("batches")}
            />
          </div>
        )}
        {tab === "all" && data && items.length > 0 && (
          <AllItems
            locationId={props.selectedLocation}
            items={items}
            sources={sources}
            provenance={filter.provenance}
            data={data}
            named={named}
            selectedItem={selectedItem}
            onSelect={(id) => {
              setSelectedItem(id);
              setTab("condition");
            }}
          />
        )}
        {tab === "batches" && <StockPanel {...props} />}
        {tab === "inbound" && <InboundPanel {...props} />}
        {tab === "master" && <MasterDataPanel {...props} />}
      </Tabs>
    </>
  );
}
