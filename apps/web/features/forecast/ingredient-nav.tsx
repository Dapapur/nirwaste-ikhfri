import { useEffect, useRef } from "react";
import {
  ChartLineDownIcon,
  HourglassMediumIcon,
  MinusCircleIcon,
} from "@phosphor-icons/react";
import { IngredientThumb } from "@/components/shared/ingredient";
import type { Risk } from "@/features/analysis/types";
import { quantity } from "@/lib/format";

type RiskRow = Risk["items"][number];

/** Projected expiry comes first; a shortage shows when nothing expires. */
function condition(row?: RiskRow) {
  if (!row) return { text: "Risiko tidak tersedia", icon: MinusCircleIcon };
  if (Number(row.projected_expired_qty ?? 0) > 0)
    return {
      text: `${quantity(row.projected_expired_qty, row.unit)} kedaluwarsa`,
      tone: "projected",
      icon: HourglassMediumIcon,
    };
  if (row.projected_expired_qty === null)
    return { text: "Kedaluwarsa tidak tersedia", icon: MinusCircleIcon };
  if (Number(row.unmet_qty ?? 0) > 0)
    return {
      text: `${quantity(row.unmet_qty, row.unit)} tak terpenuhi`,
      tone: "attention",
      icon: ChartLineDownIcon,
    };
  if (row.unmet_qty === null)
    return { text: "Pemenuhan tidak tersedia", icon: MinusCircleIcon };
  return { text: "Tanpa proyeksi risiko" };
}

/** The analysed ingredients. Choosing one only changes what is inspected. */
export function IngredientNav({
  itemIds,
  itemName,
  risk,
  value,
  onChange,
}: {
  itemIds: string[];
  itemName: (id: string) => string;
  risk: Risk | null;
  value: string;
  onChange: (id: string) => void;
}) {
  const strip = useRef<HTMLDivElement>(null);

  // Keeps the inspected ingredient visible without moving the page.
  useEffect(() => {
    const chosen = strip.current?.querySelector<HTMLElement>(
      '[aria-pressed="true"]',
    );
    if (!strip.current || !chosen) return;
    const frame = strip.current.getBoundingClientRect();
    const box = chosen.getBoundingClientRect();
    if (box.left < frame.left || box.right > frame.right)
      strip.current.scrollLeft +=
        box.left - frame.left - (frame.width - box.width) / 2;
  }, [value]);

  return (
    <div
      ref={strip}
      className="ingredient-nav"
      role="group"
      aria-label="Periksa bahan"
    >
      {itemIds.map((id) => {
        const {
          text,
          tone,
          icon: Icon,
        } = condition(risk?.items.find((row) => row.item_id === id));
        return (
          <button
            key={id}
            type="button"
            aria-pressed={id === value}
            onClick={() => onChange(id)}
          >
            <IngredientThumb name={itemName(id)} size={28} />
            <span>
              <strong>{itemName(id)}</strong>
              <small className={tone}>
                {Icon && <Icon size={14} aria-hidden="true" />}
                {text}
              </small>
            </span>
          </button>
        );
      })}
    </div>
  );
}
