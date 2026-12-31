import { useEffect, useRef, useState } from "react";
import { flushSync } from "react-dom";
import {
  ArrowClockwiseIcon,
  CalendarBlankIcon,
  CaretDownIcon,
} from "@phosphor-icons/react";
import { FormField } from "@/components/shared/forms";
import { formatDate, formatDayMonth } from "@/lib/format";

export type MetricsFilterValue = {
  from: string;
  to: string;
  provenance: string;
};

function periodLabel(from: string, to: string) {
  if (!from || !to) return "Pilih periode";
  const start =
    from.slice(0, 4) === to.slice(0, 4)
      ? formatDayMonth(from)
      : formatDate(from);
  return `${start} – ${formatDate(to)}`;
}

/** Period and provenance in one bar. The dates open on demand. */
export function MetricsFilter({
  value,
  loading,
  onChange,
  onReload,
}: {
  value: MetricsFilterValue;
  loading: boolean;
  onChange: (value: MetricsFilterValue) => void;
  onReload: () => void;
}) {
  const [open, setOpen] = useState(false);
  const period = useRef<HTMLDivElement>(null);
  const trigger = useRef<HTMLButtonElement>(null);
  const set = (change: Partial<MetricsFilterValue>) =>
    onChange({ ...value, ...change });

  useEffect(() => {
    if (!open) return;
    const closeOutside = (event: PointerEvent) => {
      if (!period.current?.contains(event.target as Node)) setOpen(false);
    };
    document.addEventListener("pointerdown", closeOutside);
    return () => document.removeEventListener("pointerdown", closeOutside);
  }, [open]);

  return (
    <form
      className="filter-bar"
      aria-label="Saring data"
      onSubmit={(event) => {
        event.preventDefault();
        setOpen(false);
        onReload();
      }}
      // A hidden date field cannot show why it was refused.
      onInvalidCapture={() => flushSync(() => setOpen(true))}
    >
      <div
        ref={period}
        className="filter-period"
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
          aria-controls="metrics-period"
          onClick={() => setOpen(!open)}
        >
          <CalendarBlankIcon size={18} aria-hidden="true" />
          <span className="sr-only">Periode </span>
          {periodLabel(value.from, value.to)}
          <CaretDownIcon size={12} weight="bold" aria-hidden="true" />
        </button>
        <div id="metrics-period" className="filter-popover" hidden={!open}>
          <FormField label="Dari">
            <input
              type="date"
              value={value.from}
              max={value.to}
              required
              onChange={(event) => set({ from: event.target.value })}
            />
          </FormField>
          <FormField label="Sampai">
            <input
              type="date"
              value={value.to}
              min={value.from}
              required
              onChange={(event) => set({ to: event.target.value })}
            />
          </FormField>
        </div>
      </div>
      <select
        aria-label="Asal data"
        value={value.provenance}
        onChange={(event) => set({ provenance: event.target.value })}
      >
        <option value="all">Semua asal data</option>
        <option value="observed">Teramati</option>
        <option value="synthetic">Simulasi</option>
        <option value="derived">Turunan</option>
      </select>
      <button
        className="filter-reload"
        disabled={loading}
        aria-label={loading ? "Memuat" : "Muat ulang"}
        title="Muat ulang"
      >
        <ArrowClockwiseIcon size={18} aria-hidden="true" />
      </button>
    </form>
  );
}
