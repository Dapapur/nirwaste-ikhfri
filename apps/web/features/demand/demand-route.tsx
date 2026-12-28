"use client";

import { DemandPage } from "@/features/demand/demand-page";
import { useWorkspace } from "@/features/workspace/provider";

export function DemandRoute() {
  const workspace = useWorkspace();
  if (!workspace.selectedLocation) return null;
  return <DemandPage {...workspace} />;
}
