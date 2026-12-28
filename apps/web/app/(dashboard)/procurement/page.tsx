import type { Metadata } from "next";
import { AnalysisRoute } from "@/features/analysis/analysis-route";

export const metadata: Metadata = { title: "Pengadaan" };

export default function ProcurementPage() {
  return <AnalysisRoute page="procurement" />;
}
