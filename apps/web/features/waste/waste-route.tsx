"use client";

import { WastePage } from "@/features/waste/waste-page";
import { useWorkspace } from "@/features/workspace/provider";

export function WasteRoute() {
  const workspace = useWorkspace();
  if (!workspace.selectedLocation) return null;
  return <WastePage {...workspace} />;
}
