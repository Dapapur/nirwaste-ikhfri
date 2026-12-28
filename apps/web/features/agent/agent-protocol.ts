export type ToolExecution = {
  name: string;
  status: "ok" | "partial" | "rejected" | "unavailable";
  error_code?: string;
  result?: Record<string, unknown>;
};
export type AgentResponse = {
  run_id: string;
  status: "ok" | "partial" | "unavailable";
  answer: string | null;
  evidence_ids: string[];
  tool_executions: ToolExecution[];
  verified_results: Record<string, unknown>[];
  proposal_id: string | null;
  proposal_status: "pending" | null;
  failure_code: string | null;
  answer_source?: "verified_fallback";
  token_usage: Record<string, unknown> | null;
  forecast_models: {
    model: string;
    model_version: string;
    provisional: boolean;
  }[];
  limitations: string[];
};
export type AgentRequestBody = {
  message: string;
  order_bounds?: Record<string, string>;
};
export type StoredAgentRequest = {
  actorId: string;
  locationId: string;
  body: AgentRequestBody;
  key: string;
};

export function isPositiveDecimal(value: string) {
  return /^(?:0|[1-9]\d{0,14})(?:\.\d{1,3})?$/.test(value) && Number(value) > 0;
}

export function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

export function parseStoredAgentRequest(
  value: unknown,
  actorId: string,
  locationId: string,
): StoredAgentRequest | null {
  if (
    !isRecord(value) ||
    value.actorId !== actorId ||
    value.locationId !== locationId ||
    typeof value.key !== "string" ||
    !/^[0-9a-f-]{36}$/i.test(value.key) ||
    !isRecord(value.body) ||
    Object.keys(value.body).some(
      (key) => !["message", "order_bounds"].includes(key),
    ) ||
    typeof value.body.message !== "string" ||
    value.body.message.length < 1 ||
    value.body.message.length > 4000
  )
    return null;
  const bounds = value.body.order_bounds;
  if (bounds !== undefined && !isPositiveBounds(bounds)) return null;
  return {
    actorId,
    locationId,
    key: value.key,
    body: {
      message: value.body.message,
      ...(bounds ? { order_bounds: bounds } : {}),
    },
  };
}

function isPositiveBounds(value: unknown): value is Record<string, string> {
  return (
    isRecord(value) &&
    Object.keys(value).length <= 100 &&
    Object.values(value).every(
      (quantity) => typeof quantity === "string" && isPositiveDecimal(quantity),
    )
  );
}

export function isAgentResponse(value: unknown): value is AgentResponse {
  if (!isRecord(value)) return false;
  return (
    typeof value.run_id === "string" &&
    ["ok", "partial", "unavailable"].includes(String(value.status)) &&
    (typeof value.answer === "string" || value.answer === null) &&
    Array.isArray(value.evidence_ids) &&
    Array.isArray(value.tool_executions) &&
    Array.isArray(value.verified_results) &&
    (typeof value.proposal_id === "string" || value.proposal_id === null) &&
    (value.proposal_status === "pending" || value.proposal_status === null) &&
    (typeof value.failure_code === "string" || value.failure_code === null) &&
    (isRecord(value.token_usage) || value.token_usage === null) &&
    Array.isArray(value.forecast_models) &&
    Array.isArray(value.limitations)
  );
}
