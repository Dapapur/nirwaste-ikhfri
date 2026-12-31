import { useState, type FocusEvent, type KeyboardEvent } from "react";

const STEPS = {
  x: { ArrowRight: 1, ArrowLeft: -1 },
  y: { ArrowDown: 1, ArrowUp: -1 },
  /** Days across, weeks down. */
  week: { ArrowRight: 1, ArrowLeft: -1, ArrowDown: 7, ArrowUp: -7 },
} as const;

// Focus in one chart and the pointer in another would show two tooltips.
const open: { owner: unknown; close: () => void } = {
  owner: null,
  close: () => {},
};

/**
 * The mark being read, by pointer or keyboard. A chart is one tab stop; arrows,
 * Home and End move between marks and Escape closes the reading.
 */
export function useChartCursor({
  count,
  axis = "x",
  start = 0,
  onChange,
}: {
  count: number;
  axis?: keyof typeof STEPS;
  /** Where keyboard reading begins. */
  start?: number;
  onChange?: (index: number | null) => void;
}) {
  const [index, setIndex] = useState<number | null>(null);
  const active = index !== null && index < count ? index : null;
  const set = (next: number | null) => {
    if (next === active) return;
    if (next !== null) {
      if (open.owner !== setIndex) open.close();
      open.owner = setIndex;
      open.close = () => {
        setIndex(null);
        onChange?.(null);
      };
    } else if (open.owner === setIndex) {
      open.owner = null;
      open.close = () => {};
    }
    setIndex(next);
    onChange?.(next);
  };
  return {
    active,
    set,
    events: {
      onKeyDown(event: KeyboardEvent) {
        if (event.key === "Escape" && active !== null) {
          event.stopPropagation();
          return set(null);
        }
        const step = (STEPS[axis] as Record<string, number>)[event.key];
        const target =
          event.key === "Home"
            ? 0
            : event.key === "End"
              ? count - 1
              : step && (active === null ? start : active + step);
        if (target === undefined || event.altKey || event.ctrlKey) return;
        event.preventDefault();
        if (target >= 0 && target < count) set(target);
      },
      onFocus(event: FocusEvent) {
        if (count && event.target.matches(":focus-visible")) set(start);
      },
      onBlur: () => set(null),
      // A finger lifts after every tap, so only a mouse leaving closes it.
      onPointerLeave(event: { pointerType: string }) {
        if (event.pointerType === "mouse") set(null);
      },
    },
  };
}
