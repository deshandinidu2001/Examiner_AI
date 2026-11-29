import type { NextRequest } from "next/server";

type Context = { params: Promise<{ slug: string[] }> };

const routes = {
  GET: /^\/(?:auth\/me|subjects|documents\/\d+\/pdf|admin\/documents|exam\/(?:papers|topics)|sessions\/\d+(?:\/result)?)$/,
  POST: /^\/(?:auth\/(?:register|login|refresh|logout)|ask|sessions(?:\/\d+\/(?:advance|submit))?)$/,
  PUT: /^\/sessions\/\d+\/answers\/\d+$/,
};

async function proxy(request: NextRequest, context: Context) {
  const { slug } = await context.params;
  const path = "/" + slug.join("/");
  const method = request.method as keyof typeof routes;
  if (!routes[method]?.test(path)) {
    return Response.json({ detail: "Route unavailable." }, { status: 404 });
  }
  const origin = request.headers.get("origin");
  const host = request.headers.get("host");
  const scheme = request.headers.get("x-forwarded-proto") ?? request.nextUrl.protocol.slice(0, -1);
  if (method !== "GET" && origin && origin !== `${scheme}://${host}`) {
    return Response.json({ detail: "Origin unavailable." }, { status: 403 });
  }

  const outbound = new Headers();
  for (const header of ["authorization", "content-type", "cookie", "range"]) {
    const value = request.headers.get(header);
    if (value) outbound.set(header, value);
  }
  let upstream: Response;
  try {
    const base = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
    const url = new URL(path, base);
    url.search = request.nextUrl.search;
    upstream = await fetch(url, {
      method,
      headers: outbound,
      body: method !== "GET" ? await request.arrayBuffer() : undefined,
      signal: request.signal,
      cache: "no-store",
      redirect: "error",
    });
  } catch {
    return Response.json({ detail: "The API is unavailable." }, { status: 503 });
  }
  const headers = new Headers({ "Cache-Control": "no-store" });
  for (const header of ["content-type", "content-range", "accept-ranges", "www-authenticate"]) {
    const value = upstream.headers.get(header);
    if (value) headers.set(header, value);
  }
  for (const cookie of upstream.headers.getSetCookie()) {
    headers.append("Set-Cookie", cookie);
  }
  return new Response(upstream.body, { status: upstream.status, headers });
}

export { proxy as GET, proxy as POST, proxy as PUT };
