import type { Metadata } from "next";
import { DemandRoute } from "@/features/demand/demand-route";

export const metadata: Metadata = { title: "Permintaan" };

export default function DemandPage() {
  return <DemandRoute />;
}
