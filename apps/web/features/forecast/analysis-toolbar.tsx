import type { FormEvent } from "react";
import type { Item } from "@/app/lib/api";
import { ItemScope } from "@/features/forecast/item-scope";

const HORIZONS = Array.from({ length: 30 }, (_, index) => index + 1);

/** Parameters of the next calculation, in one bar. */
export function AnalysisToolbar({
  asOf,
  horizon,
  items,
  excluded,
  itemsUnavailable,
  busy,
  onAsOf,
  onHorizon,
  onExcluded,
  onSubmit,
}: {
  asOf: string;
  horizon: number;
  items: Item[];
  excluded: string[];
  itemsUnavailable: boolean;
  busy: boolean;
  onAsOf: (value: string) => void;
  onHorizon: (value: number) => void;
  onExcluded: (value: string[]) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
}) {
  return (
    <form
      className="analysis-bar"
      aria-label="Parameter analisis"
      onSubmit={onSubmit}
    >
      <div className="analysis-params">
        <label>
          <span>Tanggal operasional</span>
          <input
            type="date"
            required
            value={asOf}
            onChange={(event) => onAsOf(event.target.value)}
          />
        </label>
        <label>
          <span>Rentang</span>
          <select
            value={horizon}
            onChange={(event) => onHorizon(Number(event.target.value))}
          >
            {HORIZONS.map((days) => (
              <option key={days} value={days}>
                {days} hari
              </option>
            ))}
          </select>
        </label>
        <ItemScope
          items={items}
          excluded={excluded}
          unavailable={itemsUnavailable}
          onChange={onExcluded}
        />
      </div>
      <button
        className="button primary"
        disabled={
          busy || items.every((item) => excluded.includes(item.item_id))
        }
      >
        {busy ? "Menghitung…" : "Hitung prediksi"}
      </button>
    </form>
  );
}
