"use client";

import { InventoryPage } from "@/features/inventory/inventory-page";
import { useWorkspace } from "@/features/workspace/provider";

export function InventoryRoute() {
  const workspace = useWorkspace();
  if (!workspace.selectedLocation) return null;
  return <InventoryPage {...workspace} />;
}
