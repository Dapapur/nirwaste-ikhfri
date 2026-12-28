import assert from "node:assert/strict";
import test from "node:test";

test("the Indonesian home page renders", async () => {
  const response = await fetch(
    process.env.SMOKE_WEB_URL ?? "http://127.0.0.1:3000",
    { signal: AbortSignal.timeout(5000) },
  );

  assert.equal(response.status, 200);
  const html = await response.text();
  assert.match(html, /<html lang="id"/);
  assert.match(html, /<h1[^>]*>NIRWASTE<\/h1>/);
});

test("operational pages render the shared authenticated shell", async () => {
  const base = process.env.SMOKE_WEB_URL ?? "http://127.0.0.1:3000";
  for (const path of [
    "/inventory",
    "/demand",
    "/waste",
    "/forecast",
    "/procurement",
    "/agent",
  ]) {
    const response = await fetch(new URL(path, base), {
      signal: AbortSignal.timeout(5000),
    });
    assert.equal(response.status, 200, path);
    assert.match(await response.text(), /NIRWASTE/);
  }
});

test("same-origin proxy preserves authentication and rejects foreign origins", async () => {
  const base = process.env.SMOKE_WEB_URL ?? "http://127.0.0.1:3000";
  const origin = new URL(base).origin;
  const unauthenticated = await fetch(new URL("/api/session", base), {
    headers: { Accept: "application/json" },
    signal: AbortSignal.timeout(5000),
  });
  assert.equal(unauthenticated.status, 401);
  assert.equal((await unauthenticated.json()).error.code, "UNAUTHENTICATED");

  const crossOrigin = await fetch(new URL("/api/session", base), {
    method: "POST",
    headers: {
      Origin: "https://attacker.invalid",
      "Content-Type": "application/json",
    },
    body: JSON.stringify({ email: "invalid@example.test", password: "x" }),
    signal: AbortSignal.timeout(5000),
  });
  assert.equal(crossOrigin.status, 403);
  assert.equal((await crossOrigin.json()).error.code, "FORBIDDEN");

  const agentRoute = await fetch(
    new URL(
      "/api/v1/locations/00000000-0000-4000-8000-000000000000/agent/runs",
      base,
    ),
    {
      method: "POST",
      headers: {
        Origin: origin,
        "Content-Type": "application/json",
        "X-CSRF-Token": "invalid",
        "Idempotency-Key": "smoke-agent-route",
      },
      body: JSON.stringify({ message: "Read only check" }),
      signal: AbortSignal.timeout(5000),
    },
  );
  assert.equal(agentRoute.status, 403);
  assert.equal((await agentRoute.json()).error.code, "FORBIDDEN");

  const forecastRoute = await fetch(
    new URL(
      "/api/v1/locations/00000000-0000-4000-8000-000000000000/forecasts/00000000-0000-4000-8000-000000000001",
      base,
    ),
    { signal: AbortSignal.timeout(5000) },
  );
  assert.equal(forecastRoute.status, 401);
  assert.equal((await forecastRoute.json()).error.code, "UNAUTHENTICATED");

  const decisionRoute = await fetch(
    new URL(
      "/api/v1/locations/00000000-0000-4000-8000-000000000000/proposals/00000000-0000-4000-8000-000000000001/decision",
      base,
    ),
    {
      method: "POST",
      headers: { Origin: origin, "Content-Type": "application/json" },
      body: "{}",
      signal: AbortSignal.timeout(5000),
    },
  );
  assert.equal(decisionRoute.status, 403);
  assert.equal((await decisionRoute.json()).error.code, "FORBIDDEN");

  const invalidSameOrigin = await fetch(new URL("/api/session", base), {
    method: "POST",
    headers: { Origin: origin, "Content-Type": "application/json" },
    body: JSON.stringify({ email: "invalid@example.test" }),
    signal: AbortSignal.timeout(5000),
  });
  assert.equal(invalidSameOrigin.status, 422);
  assert.equal((await invalidSameOrigin.json()).error.code, "INVALID_INPUT");
});
