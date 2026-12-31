import { StackedBar, type BarSegment } from "@/components/charts/stacked-bar";
import type { Tone } from "@/components/charts/tones";
import {
  isPositive,
  metricText,
  type Metric,
} from "@/features/metrics/metrics";
import { wasteSourceLabel } from "@/lib/labels";

const TONES: Record<string, Tone> = {
  measured: "measured",
  estimated: "estimated",
  simulated: "simulated",
};
const tone = (metric: Metric): Tone =>
  TONES[String(metric.provenance.measurement_kind)] ?? "withheld";

/** Length of the bar only. Totals across sources are never printed. */
export const wasteLength = (metrics: Metric[]) =>
  metrics
    .filter(isPositive)
    .reduce((sum, metric) => sum + Number(metric.value), 0);

/**
 * Recorded waste of one ingredient, split the way the API reports it: by how it
 * was measured and where the data comes from. The API does not return the
 * recorded reason; once it does, reasons become the segments here.
 */
export function RecordedWaste({
  name,
  metrics,
  scale,
}: {
  name: string;
  /** Metrics of one ingredient, so they share one unit. */
  metrics: Metric[];
  /** Longest bar in a list. Without it the bar fills its track. */
  scale?: number;
}) {
  const recorded = metrics.filter(isPositive);
  const segments: BarSegment[] = recorded.map((metric, index) => ({
    key: String(index),
    value: metric.value!,
    tone: tone(metric),
    reading: {
      title: name,
      rows: [
        {
          value: metricText(metric),
          label: wasteSourceLabel(metric.provenance),
          tone: tone(metric),
        },
      ],
      note: metric.coverage.events
        ? `${metric.coverage.events} catatan`
        : undefined,
    },
  }));
  return (
    <>
      <StackedBar
        label={`Limbah tercatat ${name} menurut cara mengukur`}
        segments={segments}
        total={scale ?? wasteLength(recorded)}
      />
      <dl className="waste-parts">
        {recorded.map((metric, index) => (
          <div key={index}>
            <dt>
              <i className={`swatch tone-${tone(metric)}`} />
              {wasteSourceLabel(metric.provenance)}
            </dt>
            <dd>{metricText(metric)}</dd>
          </div>
        ))}
      </dl>
    </>
  );
}
