import {
  CalendarXIcon,
  ChartLineDownIcon,
  ClockCountdownIcon,
  HourglassMediumIcon,
  PackageIcon,
  type Icon,
} from "@phosphor-icons/react";
import type { Item } from "@/app/lib/api";
import type { Condition, ConditionKey } from "@/features/overview/conditions";
import type { Metric, MetricsResponse } from "@/features/metrics/metrics";
import { formatDate } from "@/lib/format";
import { noteLabel, provenanceLabel } from "@/lib/labels";

const INDICATORS: Record<
  ConditionKey,
  { label: string; icon: Icon; tone: string }
> = {
  expired: { label: "Sudah kedaluwarsa", icon: CalendarXIcon, tone: "danger" },
  expiring: {
    label: "Kedaluwarsa besok",
    icon: ClockCountdownIcon,
    tone: "warning",
  },
  projected: {
    label: "Proyeksi kedaluwarsa",
    icon: HourglassMediumIcon,
    tone: "warning",
  },
  shortage: {
    label: "Proyeksi kekurangan",
    icon: ChartLineDownIcon,
    tone: "warning",
  },
};
// The items endpoint returns one page of this size.
const ITEM_PAGE = 100;

/** What the location needs, as a share of its ingredients where one is known. */
function verdict(conditions: Condition[], total: number) {
  const flagged = (keys: ConditionKey[]) =>
    new Set(
      conditions
        .filter(({ key }) => keys.includes(key))
        .flatMap((entry) => entry.flagged.map(({ item }) => item.item_id)),
    ).size;
  if (!total) return { text: "Belum ada bahan yang dipantau" };
  const urgent = flagged(["expired", "expiring"]);
  if (urgent)
    return { count: urgent, text: "bahan harus ditangani hari ini", urgent };
  const any = flagged(["projected", "shortage"]);
  if (any) return { count: any, text: "bahan perlu diperiksa" };
  return conditions.some(({ known }) => known < total)
    ? { text: "Kondisi lokasi belum dapat dipastikan" }
    : { count: 0, text: "bahan ditandai hari ini" };
}

/** The state of the whole location as one share and five counts. */
export function StatusBand({
  items,
  conditions,
  data,
  risk,
  demand,
}: {
  items: Item[];
  conditions: Condition[];
  data: MetricsResponse;
  risk?: Metric;
  demand: Metric[];
}) {
  const total = items.length;
  const { count, text, urgent } = verdict(conditions, total);
  const kinds = [
    ...new Set(
      demand
        .filter((metric) => metric.status === "available")
        .map((metric) => provenanceLabel(metric.provenance.kind)),
    ),
  ];
  const horizon = risk?.period.horizon_days;
  const cutoff = risk?.period.cutoff;
  const position = data.operational_cutoff.date;
  return (
    <section className="status-band" aria-label="Status lokasi">
      <h2>
        {count !== undefined && (
          <span className={urgent ? "share urgent" : "share"}>
            <span aria-hidden="true">
              {count}
              <i>/{total}</i>
            </span>
            <span className="sr-only">
              {count} dari {total}{" "}
            </span>
          </span>
        )}
        {text}
      </h2>
      <div className="indicators">
        <dl>
          <div className="stock">
            <dt>Jenis bahan</dt>
            <dd>
              <PackageIcon size={20} aria-hidden="true" />
              <strong>{total}</strong> dipantau
            </dd>
            {total >= ITEM_PAGE && (
              <dd className="note">Sedikitnya, daftar terpotong</dd>
            )}
          </div>
          {conditions.map(({ key, known, flagged }) => {
            const { label, icon: Icon, tone } = INDICATORS[key];
            return (
              <div key={key} className={flagged.length ? tone : undefined}>
                <dt>{label}</dt>
                <dd>
                  <Icon size={20} aria-hidden="true" />
                  {known ? (
                    <>
                      <strong>{flagged.length}</strong> bahan
                    </>
                  ) : (
                    "Tidak tersedia"
                  )}
                </dd>
                {known > 0 && known < total && (
                  <dd className="note">
                    {known} dari {total} dinilai
                  </dd>
                )}
              </div>
            );
          })}
        </dl>
        <p>
          Posisi {formatDate(position)}.{" "}
          {horizon && cutoff
            ? `Proyeksi ${horizon} hari ${cutoff === position ? "ke depan" : `sejak ${formatDate(cutoff)}`}.`
            : risk?.limitations.map(noteLabel).join(" ")}{" "}
          {kinds.length > 0 &&
            `Asal data permintaan: ${kinds.join(", ").toLowerCase()}.`}
        </p>
      </div>
    </section>
  );
}
