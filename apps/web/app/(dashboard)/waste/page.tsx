import type { Metadata } from "next";
import { WasteRoute } from "@/features/waste/waste-route";

export const metadata: Metadata = { title: "Limbah" };

export default function WastePage() {
  return <WasteRoute />;
}
