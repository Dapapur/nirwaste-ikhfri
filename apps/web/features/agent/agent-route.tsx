"use client";

import { useWorkspace } from "@/features/workspace/provider";
import { AgentAssistant } from "@/features/agent/agent-assistant";

export function AgentRoute() {
  const { selectedLocation, session, canWrite, items, todayDate } =
    useWorkspace();
  if (!selectedLocation || !session || !todayDate) return null;
  return (
    <AgentAssistant
      key={`${session.actor.id}:${selectedLocation}`}
      actorId={session.actor.id}
      locationId={selectedLocation}
      csrfToken={session.csrf_token}
      canWrite={canWrite}
      items={items}
      operationalDate={todayDate}
    />
  );
}
