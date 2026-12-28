import type { Metadata } from "next";
import { OverviewRoute } from "@/features/overview/overview-route";

export const metadata: Metadata = { title: "Ringkasan" };

export default function OverviewPage() {
  return <OverviewRoute />;
}
