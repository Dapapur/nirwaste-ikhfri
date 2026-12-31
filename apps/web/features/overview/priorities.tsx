import Link from "next/link";
import {
  ArrowRightIcon,
  CaretRightIcon,
  ChartLineDownIcon,
  CheckCircleIcon,
  FileTextIcon,
  HourglassMediumIcon,
} from "@phosphor-icons/react";
import type { Item } from "@/app/lib/api";
import { IngredientThumb } from "@/components/shared/ingredient";
import type { Condition, ConditionKey } from "@/features/overview/conditions";
import { isPositive, metricText, type Named } from "@/features/metrics/metrics";

const TEXT: Record<ConditionKey, { text: string; tone: string }> = {
  expired: { text: "sudah kedaluwarsa", tone: "danger-text" },
  expiring: { text: "kedaluwarsa besok", tone: "warning-text" },
  projected: { text: "diproyeksikan kedaluwarsa", tone: "warning-text" },
  shortage: { text: "permintaan tak terpenuhi", tone: "strong" },
};
const PROPOSALS = [
  { name: "proposals.stale", text: "proposal dengan bukti berubah" },
  { name: "proposals.expired", text: "proposal kedaluwarsa" },
];
const SHOWN = 5;

type Row = {
  item: Item;
  facts: { key: ConditionKey; amounts: string[] }[];
};

function destination(row: Row, canWrite: boolean) {
  // Conditions arrive most urgent first, so the first fact decides.
  switch (row.facts[0].key) {
    case "expired":
      return canWrite
        ? { href: "/waste", label: "Catat limbah" }
        : { href: "/inventory", label: "Lihat bahan" };
    case "shortage":
      return { href: "/procurement", label: "Buka pengadaan" };
    default:
      return { href: "/inventory", label: "Lihat bahan" };
  }
}

/**
 * One row per ingredient, most urgent condition first. Stock that may be lost
 * is kept apart from stock that is missing, because the remedies differ.
 */
export function Priorities({
  items,
  conditions,
  named,
  canWrite,
  onSelect,
}: {
  items: Item[];
  conditions: Condition[];
  named: Named;
  canWrite: boolean;
  onSelect: (itemId: string) => void;
}) {
  const rows = new Map<string, Row>();
  for (const { key, flagged } of conditions)
    for (const { item, amounts } of flagged) {
      const row = rows.get(item.item_id) ?? { item, facts: [] };
      row.facts.push({ key, amounts });
      rows.set(item.item_id, row);
    }
  const ordered = [...rows.values()];
  const proposals = PROPOSALS.flatMap(({ name, text }) =>
    named(name)
      .filter(isPositive)
      .map((metric) => `${metricText(metric)} ${text}`),
  );
  const incomplete = conditions.some(({ known }) => known < items.length);

  const expiry = ordered.filter(({ facts }) => facts[0].key !== "shortage");
  const shortage = ordered.filter(({ facts }) => facts[0].key === "shortage");

  const line = (row: Row) => {
    const { href, label } = destination(row, canWrite);
    const [first, ...others] = row.facts;
    return (
      <li key={row.item.item_id}>
        <Link href={href} onClick={() => onSelect(row.item.item_id)}>
          <IngredientThumb name={row.item.name} size={32} />
          <strong>{row.item.name}</strong>
          <span className="amount">
            <b className={TEXT[first.key].tone}>
              {first.amounts.join(" dan ")}
            </b>
            {first.key !== "shortage" && <span>{TEXT[first.key].text}</span>}
          </span>
          {others.length > 0 && (
            <span className="also">
              {others
                .map(
                  ({ key, amounts }) =>
                    `${amounts.join(" dan ")} ${TEXT[key].text}`,
                )
                .join(", ")}
            </span>
          )}
          <span className="sr-only">. {label}</span>
          <CaretRightIcon size={16} aria-hidden="true" />
        </Link>
      </li>
    );
  };
  const list = (rows: Row[]) => (
    <>
      <ul>{rows.slice(0, SHOWN).map(line)}</ul>
      {rows.length > SHOWN && (
        <details className="disclosure">
          <summary>{rows.length - SHOWN} bahan lainnya</summary>
          <ul>{rows.slice(SHOWN).map(line)}</ul>
        </details>
      )}
    </>
  );

  return (
    <section className="surface priorities">
      <h2>Prioritas hari ini</h2>
      {expiry.length > 0 && (
        <div className="expiry">
          <h3 className={TEXT[expiry[0].facts[0].key].tone}>
            <HourglassMediumIcon size={18} aria-hidden="true" />
            Risiko kedaluwarsa
          </h3>
          {list(expiry)}
        </div>
      )}
      {shortage.length > 0 && (
        <div className="shortage">
          <h3>
            <ChartLineDownIcon size={18} aria-hidden="true" />
            Proyeksi kekurangan
            <Link className="go" href="/procurement">
              Buka pengadaan
              <ArrowRightIcon size={16} aria-hidden="true" />
            </Link>
          </h3>
          {list(shortage)}
        </div>
      )}
      {proposals.length > 0 && (
        <ul>
          {proposals.map((text) => (
            <li key={text}>
              <Link href="/procurement">
                <span className="thumb">
                  <FileTextIcon size={22} aria-hidden="true" />
                </span>
                <strong>{text}</strong>
                <span className="sr-only">. Buka pengadaan</span>
                <CaretRightIcon size={16} aria-hidden="true" />
              </Link>
            </li>
          ))}
        </ul>
      )}
      {!items.length && !proposals.length && (
        <p>Tambahkan bahan di Persediaan, bagian Data master.</p>
      )}
      {items.length > 0 &&
        !ordered.length &&
        !proposals.length &&
        !incomplete && (
          <p className="calm">
            <CheckCircleIcon size={20} aria-hidden="true" />
            Tidak ada kondisi yang ditandai pada data ini.
          </p>
        )}
      {incomplete && (
        <p>
          Sebagian kondisi tidak tersedia, jadi daftar ini mungkin belum
          lengkap.{" "}
          <Link className="text-link" href="/forecast">
            Buka prediksi dan risiko
          </Link>
        </p>
      )}
    </section>
  );
}
