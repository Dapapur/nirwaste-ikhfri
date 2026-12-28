"use client";

import { ForecastWorkspace } from "@/features/forecast/forecast-workspace";
import { ProcurementWorkspace } from "@/features/procurement/procurement-workspace";
import { useWorkspace } from "@/features/workspace/provider";

export function AnalysisRoute({ page }: { page: "forecast" | "procurement" }) {
  const { selectedLocation, session, canWrite, items } = useWorkspace();
  if (!selectedLocation || !session) return null;
  const Workspace =
    page === "forecast" ? ForecastWorkspace : ProcurementWorkspace;
  return (
    <Workspace
      key={`${session.actor.id}:${selectedLocation}`}
      locationId={selectedLocation}
      csrfToken={session.csrf_token}
      canWrite={canWrite}
      items={items}
    />
  );
}
