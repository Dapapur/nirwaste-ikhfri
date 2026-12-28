import type { NextRequest } from "next/server";

async function proxy(
  request: NextRequest,
  context: { params: Promise<{ segments: string[] }> },
) {
  const { segments } = await context.params;
  const path = segments.join("/");
  const sessionRoute = path === "session";
  const uuid =
    "[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}";
  const locationRoute = `v1/locations/${uuid}/`;
  const supportedApiRoutes: [string, RegExp][] = [
    [
      "GET",
      new RegExp(
        `^${locationRoute}(sources|items|suppliers|supplier-terms|inventory/batches|demand|inbound|metrics|proposals)$`,
      ),
    ],
    [
      "GET",
      new RegExp(
        `^${locationRoute}(forecasts|risk-reports|procurement-plans|proposals)/${uuid}$`,
      ),
    ],
    [
      "POST",
      new RegExp(
        `^${locationRoute}(sources|items|suppliers|supplier-terms|inventory/batches|inventory/movements|imports/demand|waste|inbound|snapshots|forecasts|risk-reports|procurement-plans|proposals|agent/runs)$`,
      ),
    ],
    ["POST", new RegExp(`^${locationRoute}proposals/${uuid}/decision$`)],
    ["PATCH", new RegExp(`^${locationRoute}suppliers/${uuid}$`)],
    ["PUT", new RegExp(`^${locationRoute}supplier-terms/${uuid}$`)],
    ["POST", new RegExp(`^${locationRoute}inbound/${uuid}/receive$`)],
  ];
  const validApiRoute = supportedApiRoutes.some(
    ([method, pattern]) => request.method === method && pattern.test(path),
  );
  if (
    (!sessionRoute && !validApiRoute) ||
    (sessionRoute && !["GET", "POST", "DELETE"].includes(request.method))
  ) {
    return Response.json(
      { error: { code: "NOT_FOUND", message: "Rute tidak tersedia." } },
      { status: 404 },
    );
  }

  const upstream = new URL(
    process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000",
  );
  const targetPath = path === "session" ? "/session" : `/api/${path}`;
  const target = new URL(`${targetPath}${request.nextUrl.search}`, upstream);
  const headers = new Headers();
  for (const name of [
    "accept",
    "content-type",
    "cookie",
    "x-csrf-token",
    "idempotency-key",
  ]) {
    const value = request.headers.get(name);
    if (value) headers.set(name, value);
  }

  const origin = request.headers.get("origin");
  if (origin) {
    let parsedOrigin: URL;
    try {
      parsedOrigin = new URL(origin);
    } catch {
      return Response.json(
        {
          error: {
            code: "FORBIDDEN",
            message: "Asal permintaan tidak diizinkan.",
          },
        },
        { status: 403 },
      );
    }
    const incomingHost = request.headers.get("host");
    if (
      !incomingHost ||
      parsedOrigin.host !== incomingHost ||
      parsedOrigin.protocol !== request.nextUrl.protocol
    ) {
      return Response.json(
        {
          error: {
            code: "FORBIDDEN",
            message: "Asal permintaan tidak diizinkan.",
          },
        },
        { status: 403 },
      );
    }
    headers.set("origin", upstream.origin);
  }

  try {
    const response = await fetch(target, {
      method: request.method,
      headers,
      body:
        request.method === "GET" || request.method === "HEAD"
          ? undefined
          : await request.arrayBuffer(),
      cache: "no-store",
      redirect: "manual",
      signal: AbortSignal.timeout(
        /\/agent\/runs$/.test(target.pathname) ? 35_000 : 15_000,
      ),
    });
    const responseHeaders = new Headers();
    for (const name of [
      "content-type",
      "set-cookie",
      "x-request-id",
      "retry-after",
      "idempotency-replayed",
    ]) {
      const value = response.headers.get(name);
      if (value) responseHeaders.set(name, value);
    }
    return new Response(response.body, {
      status: response.status,
      headers: responseHeaders,
    });
  } catch {
    return Response.json(
      {
        error: {
          code: "DEPENDENCY_UNAVAILABLE",
          message: "Layanan belum dapat dijangkau. Coba lagi sebentar.",
        },
      },
      { status: 503 },
    );
  }
}

export const GET = proxy;
export const POST = proxy;
export const PUT = proxy;
export const PATCH = proxy;
export const DELETE = proxy;
