import type { Metadata } from "next";
import { AnalysisRoute } from "@/features/analysis/analysis-route";

export const metadata: Metadata = { title: "Prediksi & Risiko" };

export default function ForecastPage() {
  return <AnalysisRoute page="forecast" />;
}
