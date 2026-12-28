import {
  CheckCircleIcon,
  ClockIcon,
  MinusCircleIcon,
  QuestionIcon,
  WarningIcon,
} from "@phosphor-icons/react";
import { statusLabel } from "@/lib/labels";

const tones = {
  good: {
    icon: CheckCircleIcon,
    values: [
      "approved",
      "available",
      "feasible",
      "eligible",
      "recommended",
      "not_projected_at_risk",
      "active",
      "ok",
      "received",
    ],
  },
  attention: {
    icon: ClockIcon,
    values: ["pending", "partial", "stale", "outside_horizon"],
  },
  risk: {
    icon: WarningIcon,
    values: [
      "rejected",
      "expired",
      "at_risk",
      "already_expired",
      "blocked",
      "no_feasible_positive_order",
    ],
  },
  neutral: { icon: MinusCircleIcon, values: ["unavailable", "inactive"] },
} as const;

/** The icon carries the state together with the words, never colour alone. */
export function Status({ value, label }: { value: string; label?: string }) {
  const entry = Object.entries(tones).find(([, tone]) =>
    (tone.values as readonly string[]).includes(value),
  );
  const Icon = entry?.[1].icon ?? QuestionIcon;
  return (
    <span className={`status ${entry?.[0] ?? "neutral"}`}>
      <Icon size={16} weight="fill" aria-hidden="true" />
      {label ?? statusLabel(value)}
    </span>
  );
}
