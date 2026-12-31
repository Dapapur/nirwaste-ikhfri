export const DAY = 86_400_000;
export const PLOT_MARGIN = { top: 26, right: 12, bottom: 30, left: 44 };

export const dayTime = (date: string) => Date.parse(`${date}T00:00:00Z`);
export const isoDay = (time: number) =>
  new Date(time).toISOString().slice(0, 10);
/** Monday of the week, so charts and the weekly heatmap share their dates. */
export const weekStart = (time: number) =>
  time - ((new Date(time).getUTCDay() + 6) % 7) * DAY;

function valueStep(max: number) {
  const rough = max / 4;
  const power = 10 ** Math.floor(Math.log10(rough));
  return ([1, 2, 2.5, 5].find((n) => n * power >= rough) ?? 10) * power;
}

/** Labels fall on every day, or on Mondays once days no longer fit. */
function dateTicks(first: number, last: number, dayWidth: number) {
  const fits = (days: number) => days * dayWidth >= 58;
  const short = (last - first) / DAY < 14;
  const step = short
    ? ([1, 2, 3, 4, 7].find(fits) ?? 7)
    : 7 * ([1, 2, 3, 4, 8, 13, 26].find((weeks) => fits(weeks * 7)) ?? 52);
  const monday = weekStart(first);
  const start = short ? first : monday < first ? monday + 7 * DAY : monday;
  return Array.from(
    { length: Math.max(0, Math.floor((last - start) / (step * DAY)) + 1) },
    (_, index) => start + index * step * DAY,
  );
}

export type Plot = ReturnType<typeof dayPlot>;

/** One day per band, values from zero. Pixels only, never a printed number. */
export function dayPlot({
  first,
  last,
  max,
  width,
  height,
}: {
  first: number;
  last: number;
  max: number;
  width: number;
  height: number;
}) {
  const { top, left } = PLOT_MARGIN;
  const right = width - PLOT_MARGIN.right;
  const bottom = height - PLOT_MARGIN.bottom;
  const dayWidth = (right - left) / ((last - first) / DAY + 1);
  const step = valueStep(max > 0 ? max : 1);
  const ticks = Array.from(
    { length: Math.ceil((max > 0 ? max : 1) / step) + 1 },
    (_, index) => index * step,
  );
  const ceiling = ticks[ticks.length - 1];
  return {
    top,
    right,
    bottom,
    left,
    dayWidth,
    ticks,
    dates: dateTicks(first, last, dayWidth),
    /** Centre of the day. */
    x: (time: number) => left + ((time - first) / DAY + 0.5) * dayWidth,
    y: (value: number) => bottom - (value / ceiling) * (bottom - top),
    /** Day index under a horizontal position. */
    dayAt: (x: number) =>
      Math.min(
        Math.round((last - first) / DAY),
        Math.max(0, Math.floor((x - left) / dayWidth)),
      ),
  };
}
