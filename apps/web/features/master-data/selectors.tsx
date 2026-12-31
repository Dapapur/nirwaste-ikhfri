import { IngredientThumb } from "@/components/shared/ingredient";
import { FormField } from "@/components/shared/forms";
import type { Item, Source } from "@/app/lib/api";
import { provenanceLabel } from "@/lib/labels";

export function ItemSelect({
  items,
  value,
  onChange,
}: {
  items: Item[];
  value: string;
  onChange: (value: string) => void;
}) {
  return (
    <select
      required
      value={value}
      onChange={(event) => onChange(event.target.value)}
    >
      {items.map((item) => (
        <option key={item.item_id} value={item.item_id}>
          {item.name} ({item.unit})
        </option>
      ))}
    </select>
  );
}

export function SourceSelect({ sources }: { sources: Source[] }) {
  return (
    <select name="source_id" required defaultValue="">
      <option value="" disabled>
        Pilih sumber data
      </option>
      {sources.map((source) => (
        <option key={source.source_id} value={source.source_id}>
          {provenanceLabel(source.kind)}:{" "}
          {source.origin || source.generator_run_id}
        </option>
      ))}
    </select>
  );
}

/** Remounts when the ingredient changes so its canonical unit is preselected. */
export function UnitSelect({ unit = "kg" }: { unit?: Item["unit"] }) {
  return (
    <select key={unit} name="unit" defaultValue={unit}>
      <option value="kg">kg</option>
      <option value="L">L</option>
      <option value="count">count</option>
    </select>
  );
}

const PICKER_LIMIT = 8;

/** Pictures while the list is short enough to scan, a select after that. */
export function ItemPicker({
  items,
  value,
  onChange,
  flagged = [],
}: {
  items: Item[];
  value: string;
  onChange: (value: string) => void;
  /** Ingredients the server projects expiry for. */
  flagged?: string[];
}) {
  if (!items.length || items.length > PICKER_LIMIT)
    return (
      <div className="toolbar">
        <FormField label="Bahan" wide>
          <ItemSelect items={items} value={value} onChange={onChange} />
        </FormField>
      </div>
    );
  return (
    <fieldset className="fieldset item-picker">
      <legend className="sr-only">Bahan</legend>
      {items.map((item) => (
        <label key={item.item_id}>
          <input
            type="radio"
            name="item-picker"
            value={item.item_id}
            checked={item.item_id === value}
            onChange={() => onChange(item.item_id)}
          />
          <IngredientThumb name={item.name} size={22} />
          {item.name}
          {flagged.includes(item.item_id) && (
            <i title="Ada proyeksi kedaluwarsa">
              <span className="sr-only">, ada proyeksi kedaluwarsa</span>
            </i>
          )}
        </label>
      ))}
    </fieldset>
  );
}
