"use client";

import { Overview } from "@/features/overview/overview";
import { useWorkspace } from "@/features/workspace/provider";

export function OverviewRoute() {
  const { selectedLocation, session, items, from, to, canWrite } =
    useWorkspace();
  if (!selectedLocation || !session || !from || !to) return null;
  return (
    <Overview
      key={`${session.actor.id}:${selectedLocation}`}
      locationId={selectedLocation}
      items={items}
      canWrite={canWrite}
      initialFrom={from}
      initialTo={to}
    />
  );
}
