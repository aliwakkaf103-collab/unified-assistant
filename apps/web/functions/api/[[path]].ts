interface Env {
  API_ORIGIN: string;
}

export async function onRequest(context: {
  request: Request;
  env: Env;
}): Promise<Response> {
  const { request, env } = context;
  const configuredOrigin = env.API_ORIGIN?.trim();

  if (!configuredOrigin) {
    return Response.json(
      { error: { code: "API_PROXY_NOT_CONFIGURED", message: "The API origin is not configured." } },
      { status: 503, headers: { "Cache-Control": "no-store" } },
    );
  }

  let apiOrigin: URL;
  try {
    apiOrigin = new URL(configuredOrigin);
  } catch {
    return Response.json(
      { error: { code: "API_PROXY_MISCONFIGURED", message: "The API origin is invalid." } },
      { status: 500, headers: { "Cache-Control": "no-store" } },
    );
  }

  if (
    apiOrigin.protocol !== "https:" ||
    apiOrigin.username ||
    apiOrigin.password ||
    apiOrigin.pathname !== "/" ||
    apiOrigin.search ||
    apiOrigin.hash
  ) {
    return Response.json(
      { error: { code: "API_PROXY_MISCONFIGURED", message: "The API origin must be an HTTPS origin without a path." } },
      { status: 500, headers: { "Cache-Control": "no-store" } },
    );
  }

  const incomingUrl = new URL(request.url);
  if (!incomingUrl.pathname.startsWith("/api/")) {
    return new Response("Not found", { status: 404 });
  }

  const upstreamUrl = new URL(
    `${incomingUrl.pathname}${incomingUrl.search}`,
    apiOrigin,
  );
  const headers = new Headers(request.headers);
  headers.set("Cache-Control", "no-store");

  const init: RequestInit = {
    method: request.method,
    headers,
    redirect: "manual",
  };

  if (request.method !== "GET" && request.method !== "HEAD") {
    init.body = request.body;
  }

  try {
    return await fetch(new Request(upstreamUrl, init));
  } catch {
    return Response.json(
      { error: { code: "API_UPSTREAM_UNAVAILABLE", message: "The API service is temporarily unavailable." } },
      { status: 502, headers: { "Cache-Control": "no-store" } },
    );
  }
}
