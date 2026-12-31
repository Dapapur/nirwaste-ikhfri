import type { Item, Source } from "@/app/lib/api";
import { StockLedger } from "@/features/inventory/stock-ledger";
import { useBatches } from "@/features/inventory/use-batches";
import type { MetricsResponse, Named } from "@/features/metrics/metrics";

/** Loads batches of every ingredient, so it mounts only when it is opened. */
export function AllItems({
  locationId,
  items,
  sources,
  provenance,
  data,
  named,
  selectedItem,
  onSelect,
}: {
  locationId: string;
  items: Item[];
  sources: Source[];
  provenance: string;
  data: MetricsResponse;
  named: Named;
  selectedItem: string;
  onSelect: (itemId: string) => void;
}) {
  const all = useBatches(locationId, items);
  const kinds = new Map(sources.map((row) => [row.source_id, row.kind]));
  const batches =
    all && provenance !== "all"
      ? Object.fromEntries(
          Object.entries(all).map(([id, rows]) => [
            id,
            rows?.filter((row) => kinds.get(row.source_id) === provenance),
          ]),
        )
      : all;
  return (
    <StockLedger
      items={items}
      batches={batches}
      named={named}
      cutoff={data.operational_cutoff.date}
      period={data.period}
      selectedItem={selectedItem}
      onSelect={onSelect}
    />
  );
}
