import { Meter } from "@/components/charts/meter";
import { daysBetween, formatDate } from "@/lib/format";

/** Usable part solid, the rest of the physical stock hatched. Callers print both. */
export function StockBar({
  physical,
  usable,
}: {
  physical: string | number | null | undefined;
  usable: string | number | null | undefined;
}) {
  // An empty balance has nothing to divide, so it gets no bar.
  if (usable == null || !(Number(physical) > 0)) return null;
  return (
    <Meter
      total={Number(physical)}
      parts={[
        { key: "usable", value: Number(usable), tone: "stock" },
        {
          key: "withheld",
          value: Number(physical) - Number(usable),
          tone: "withheld",
        },
      ]}
    />
  );
}

/** `expiry` is the first date the batch can no longer be used. */
export function ShelfLife({
  expiry,
  today,
}: {
  expiry: string | null;
  today: string;
}) {
  if (!expiry) return <>Batas pakai tidak diketahui</>;
  const left = daysBetween(today, expiry);
  return (
    <div className={`shelf ${left <= 0 ? "past" : left <= 2 ? "soon" : ""}`}>
      <strong>{formatDate(expiry)}</strong>
      <small>
        {left <= 0 ? "Tidak dapat dipakai" : `${left} hari masa pakai tersisa`}
      </small>
    </div>
  );
}
