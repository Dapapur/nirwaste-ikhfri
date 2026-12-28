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
