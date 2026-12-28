import type { Metadata } from "next";
import { InventoryRoute } from "@/features/inventory/inventory-route";

export const metadata: Metadata = { title: "Persediaan" };

export default function InventoryPage() {
  return <InventoryRoute />;
}
