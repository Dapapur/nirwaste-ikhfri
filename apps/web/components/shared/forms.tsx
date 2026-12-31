import type { ReactNode } from "react";
import { CheckCircleIcon, WarningIcon } from "@phosphor-icons/react";

export function FormField({
  label,
  children,
  hint,
  wide = false,
}: {
  label: string;
  children: ReactNode;
  hint?: string;
  wide?: boolean;
}) {
  return (
    <label className={`field ${wide ? "wide" : ""}`}>
      <span>{label}</span>
      {children}
      {hint && <small>{hint}</small>}
    </label>
  );
}

export function QuantityInput({ name }: { name: string }) {
  return (
    <input
      name={name}
      inputMode="decimal"
      pattern="[0-9]+([.][0-9]{1,3})?"
      title="Angka dengan titik desimal, paling banyak tiga angka di belakang titik"
      placeholder="0.000"
      required
    />
  );
}

export function Segmented<T extends string>({
  legend,
  hideLegend = false,
  stacked = false,
  name,
  value,
  options,
  onChange,
  disabled = false,
}: {
  legend: string;
  hideLegend?: boolean;
  /** A vertical list on wide screens, for choosing a section of a screen. */
  stacked?: boolean;
  name: string;
  value: T;
  options: readonly (readonly [T, string])[];
  onChange: (value: T) => void;
  disabled?: boolean;
}) {
  return (
    <fieldset className="fieldset" disabled={disabled}>
      <legend className={hideLegend ? "sr-only" : undefined}>{legend}</legend>
      <div className={`segments ${stacked ? "stacked" : ""}`}>
        {options.map(([key, label]) => (
          <label key={key}>
            <input
              type="radio"
              name={name}
              value={key}
              checked={value === key}
              onChange={() => onChange(key)}
            />
            {label}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

export function ErrorNotice({ error }: { error: string }) {
  return error ? (
    <p className="notice danger" role="alert">
      <WarningIcon size={18} weight="fill" aria-hidden="true" />
      {error}
    </p>
  ) : null;
}

export function SuccessNotice({ value }: { value: string }) {
  return value ? (
    <p className="notice success" role="status">
      <CheckCircleIcon size={18} weight="fill" aria-hidden="true" />
      {value}
    </p>
  ) : null;
}

export function Empty({ children }: { children: ReactNode }) {
  return <p className="empty">{children}</p>;
}
