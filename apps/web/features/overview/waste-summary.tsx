import Link from "next/link";
import { ArrowRightIcon } from "@phosphor-icons/react";
import type { Item } from "@/app/lib/api";
import { isKnown, isPositive, type Named } from "@/features/metrics/metrics";
import { RecordedWaste, wasteLength } from "@/features/waste/recorded-waste";
import { formatDate } from "@/lib/format";

const SHOWN = 4;

/** Disposals people recorded, never projections. */
export function WasteSummary({
  items,
  named,
  period,
}: {
  items: Item[];
  named: Named;
  period: { from: string; to: string };
}) {
  const metrics = named("waste.recorded");
  const groups = items
    .map((item) => ({
      item,
      metrics: metrics.filter(
        (metric) => metric.item_id === item.item_id && isPositive(metric),
      ),
    }))
    .filter((group) => group.metrics.length);
  // Bars compare only ingredients that share a unit.
  const longest = (unit: string) =>
    Math.max(
      ...groups
        .filter((group) => group.item.unit === unit)
        .map((group) => wasteLength(group.metrics)),
    );
  return (
    <section className="waste-summary">
      <h2>Limbah tercatat</h2>
      <p>
        {formatDate(period.from)} sampai {formatDate(period.to)}
      </p>
      {groups.length ? (
        <ul>
          {groups.slice(0, SHOWN).map(({ item, metrics: own }) => (
            <li key={item.item_id}>
              <h3>{item.name}</h3>
              <RecordedWaste
                name={item.name}
                metrics={own}
                scale={longest(item.unit)}
              />
            </li>
          ))}
        </ul>
      ) : (
        <p className="none">
          {metrics.some(isKnown)
            ? "Belum ada catatan pembuangan pada periode ini."
            : "Data limbah tidak tersedia."}
        </p>
      )}
      {groups.length > SHOWN && <p>{groups.length - SHOWN} bahan lainnya.</p>}
      <Link href="/waste">
        Buka limbah
        <ArrowRightIcon size={16} aria-hidden="true" />
      </Link>
    </section>
  );
}
