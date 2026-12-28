import type { Metadata } from "next";
import { AgentRoute } from "@/features/agent/agent-route";

export const metadata: Metadata = { title: "Asisten AI" };

export default function AgentPage() {
  return <AgentRoute />;
}
