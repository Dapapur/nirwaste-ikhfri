import { useEffect, useState } from "react";
import { request, type Batch, type Item, type Page } from "@/app/lib/api";
import { endpoint } from "@/lib/format";

/** Batches per ingredient. `null` while loading, `undefined` when unavailable. */
export function useBatches(locationId: string, items: Item[]) {
  const [batches, setBatches] = useState<Record<
    string,
    Batch[] | undefined
  > | null>(null);
  useEffect(() => {
    const controller = new AbortController();
    void Promise.all(
      items.map(async (item) => {
        const query = new URLSearchParams({
          item_id: item.item_id,
          limit: "100",
        });
        const page = await request<Page<Batch>>(
          `${endpoint(locationId, "inventory/batches")}?${query}`,
          { signal: controller.signal },
        ).catch(() => undefined);
        return [item.item_id, page?.items] as const;
      }),
    ).then((entries) => {
      if (!controller.signal.aborted) setBatches(Object.fromEntries(entries));
    });
    return () => controller.abort();
  }, [locationId, items]);
  return batches;
}
