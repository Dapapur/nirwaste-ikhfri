export const endpoint = (location: string, path: string) =>
  `/api/v1/locations/${encodeURIComponent(location)}/${path}`;
export const newId = () => crypto.randomUUID();

const UNAVAILABLE = "Tidak tersedia";
const ZONE = "Asia/Jakarta";
const DAY_MS = 86_400_000;

export const money = (value: number | null) =>
  value === null
    ? UNAVAILABLE
    : new Intl.NumberFormat("id-ID", {
        style: "currency",
        currency: "IDR",
        maximumFractionDigits: 0,
      }).format(value);

export const quantity = (
  value: string | number | null | undefined,
  unit?: string,
) => {
  const match = /^(-?)(\d+)(?:\.(\d+))?$/.exec(String(value ?? ""));
  if (!match) return UNAVAILABLE;
  const [, sign, integer, fraction = ""] = match;
  const grouped = new Intl.NumberFormat("id-ID").format(BigInt(integer));
  const decimals = fraction.replace(/0+$/, "");
  return `${sign}${grouped}${decimals ? `,${decimals}` : ""}${unit ? ` ${unit}` : ""}`;
};

export const todayJakarta = () =>
  new Intl.DateTimeFormat("en-CA", { timeZone: ZONE }).format(new Date());

const calendarDate = (value: string) => new Date(`${value}T00:00:00Z`);

/** Formats a YYYY-MM-DD business date without shifting its time zone. */
export const formatDate = (
  value: string,
  style: "medium" | "full" = "medium",
) =>
  new Intl.DateTimeFormat("id-ID", {
    dateStyle: style,
    timeZone: "UTC",
  }).format(calendarDate(value));
export const formatDayMonth = (value: string) =>
  new Intl.DateTimeFormat("id-ID", {
    day: "numeric",
    month: "short",
    timeZone: "UTC",
  }).format(calendarDate(value));
export const formatInstant = (value: string) =>
  `${new Intl.DateTimeFormat("id-ID", {
    dateStyle: "medium",
    timeStyle: "short",
    timeZone: ZONE,
  }).format(new Date(value))} WIB`;
export const daysBetween = (from: string, to: string) =>
  Math.round(
    (calendarDate(to).getTime() - calendarDate(from).getTime()) / DAY_MS,
  );

export function acquiredAtUtc(value: FormDataEntryValue | null): string {
  const localDateTime = typeof value === "string" ? value : "";
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(localDateTime)) {
    throw new Error("Masukkan waktu perolehan dalam zona WIB.");
  }
  return new Date(`${localDateTime}:00+07:00`).toISOString();
}
