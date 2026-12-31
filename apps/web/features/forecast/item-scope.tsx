import { useEffect, useRef, useState } from "react";
import { CaretDownIcon } from "@phosphor-icons/react";
import type { Item } from "@/app/lib/api";
import { IngredientName } from "@/components/shared/ingredient";

/** Which ingredients the next calculation includes. Not what the page shows. */
export function ItemScope({
  items,
  excluded,
  unavailable,
  onChange,
}: {
  items: Item[];
  excluded: string[];
  /** The ingredient list failed to load, which differs from an empty list. */
  unavailable: boolean;
  onChange: (excluded: string[]) => void;
}) {
  const [open, setOpen] = useState(false);
  const box = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const included = items.filter(
    (item) => !excluded.includes(item.item_id),
  ).length;

  useEffect(() => {
    if (!open) return;
    const closeOutside = (event: PointerEvent) => {
      if (!box.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [open]);

  return (
    <div
      ref={box}
      className="scope"
      onKeyDown={(event) => {
        if (event.key !== "Escape" || !open) return;
        setOpen(false);
        trigger.current?.focus();
      }}
      onBlur={(event) => {
        if (
          event.relatedTarget &&
          !event.currentTarget.contains(event.relatedTarget)
        )
          setOpen(false);
      }}
    >
      <button
        ref={trigger}
        type="button"
        aria-expanded={open}
        aria-controls="analysis-scope"
        disabled={!items.length}
        onClick={() => setOpen(!open)}
      >
        <span>Bahan dihitung</span>
        <strong>
          {items.length
            ? `${included} dari ${items.length}`
            : unavailable
              ? "Tidak dapat dimuat"
              : "Belum ada bahan"}
        </strong>
        <CaretDownIcon size={12} weight="bold" aria-hidden="true" />
      </button>
      <fieldset id="analysis-scope" className="scope-list" hidden={!open}>
        <legend className="sr-only">Bahan yang ikut dihitung</legend>
        {items.map((item) => (
          <label key={item.item_id}>
            <input
              type="checkbox"
              checked={!excluded.includes(item.item_id)}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? excluded.filter((id) => id !== item.item_id)
                    : [...excluded, item.item_id],
                )
              }
            />
            <IngredientName name={item.name} size={22} />
          </label>
        ))}
        {!included && <p role="status">Pilih minimal satu bahan.</p>}
      </fieldset>
    </div>
  );
}
