import Link from "next/link";
import type { Item } from "@/app/lib/api";
import { Empty } from "@/components/shared/forms";
import { IngredientName } from "@/components/shared/ingredient";
import { StockBar } from "@/components/shared/stock";
import { isKnown, metricText, type Named } from "@/features/metrics/metrics";

const SHOWN = 6;

/** Usable against physical stock. Each bar is the share of its own ingredient. */
export function StockSummary({
  items,
  named,
  onSelect,
}: {
  items: Item[];
  named: Named;
  onSelect: (itemId: string) => void;
}) {
  return (
    <section className="surface stock-summary">
      <div className="section-head">
        <div>
          <h2>Stok layak pakai</h2>
          <p>Dari stok fisik tiap bahan. Tidak dijumlahkan antarbahan.</p>
        </div>
        <Link className="button secondary" href="/inventory">
          Buka persediaan
        </Link>
      </div>
      {items.length ? (
        <ul>
          {items.slice(0, SHOWN).map((item) => {
            const usable = named("inventory.usable", item.item_id)[0];
            const physical = named("inventory.physical", item.item_id)[0];
            return (
              <li key={item.item_id}>
                <Link href="/inventory" onClick={() => onSelect(item.item_id)}>
                  <IngredientName name={item.name} size={28} />
                </Link>
                <StockBar physical={physical?.value} usable={usable?.value} />
                <span className="amount">
                  {isKnown(usable) ? (
                    <>
                      <strong>{metricText(usable)}</strong>{" "}
                      {physical && `dari ${metricText(physical)} fisik`}
                    </>
                  ) : (
                    "Tidak tersedia"
                  )}
                </span>
              </li>
            );
          })}
        </ul>
      ) : (
        <Empty>
          Belum ada bahan. Tambahkan melalui Data master di halaman Persediaan.
        </Empty>
      )}
      {items.length > SHOWN && (
        <p className="muted small">
          {items.length - SHOWN} bahan lainnya ada di halaman Persediaan.
        </p>
      )}
    </section>
  );
}
