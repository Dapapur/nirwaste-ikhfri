import { daysBetween, formatDate } from "@/lib/format";

const share = (value: number, total: number) =>
  `${total > 0 ? Math.min(100, Math.max(0, (value / total) * 100)) : 0}%`;

/** Decorative: callers print both quantities next to the bar. */
export function StockBar({
  physical,
  usable,
  scale,
}: {
  physical: string | number | null | undefined;
  usable: string | number | null | undefined;
  scale: number;
}) {
  if (physical == null || usable == null) return null;
  const total = Number(physical);
  return (
    <span className="stock-bar" aria-hidden="true">
      <span style={{ width: share(total, scale) }}>
        <i className="usable" style={{ width: share(Number(usable), total) }} />
        <i className="blocked" style={{ flex: 1 }} />
      </span>
    </span>
  );
}

/** `expiry` is the first date the batch can no longer be used. */
export function ShelfLife({
  received,
  expiry,
  today,
}: {
  received: string;
  expiry: string | null;
  today: string;
}) {
  if (!expiry) return <>Batas pakai tidak diketahui</>;
  const left = daysBetween(today, expiry);
  const span = Math.max(1, daysBetween(received, expiry));
  const tone = left <= 0 ? "past" : left <= 2 ? "soon" : "";
  return (
    <div className={`shelf ${tone}`}>
      {formatDate(expiry)}
      <div className="shelf-track" aria-hidden="true">
        <i style={{ width: left <= 0 ? "100%" : share(left, span) }} />
      </div>
      <span>
        {left <= 0 ? "Tidak dapat dipakai" : `${left} hari masa pakai tersisa`}
      </span>
    </div>
  );
}
