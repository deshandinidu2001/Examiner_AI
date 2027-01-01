import type { NextRequest } from "next/server";

type Context = { params: Promise<{ slug: string[] }> };

const routes = {
  // Keep the session-scoped booklet and scheme behind the authenticated proxy.
  GET: /^\/(?:study-plan(?:\/(?:daily|weekly))?|lessons(?:\/(?:insights|saved|\d+(?:\/progress|\/drill|\/studio|\/figure\/(?:sections|examples|reading|blocks)\/\d+)?))?|auth\/me|subjects|library|documents\/\d+\/pdf|admin\/(?:lessons|documents|uploads(?:\/jobs\/[0-9a-f-]{36})?)|progress(?:\/\d+)?|study\/(?:models|history\/[0-9a-f-]{36})|exam\/(?:schemes|chapters|papers|topics|lecture-topics|resume)|sessions\/\d+(?:\/result|\/review\/\d+)?)$/,
  POST: /^\/(?:study-plan\/(?:schedule|daily|weekly)|lessons\/\d+\/quick-check|auth\/(?:register|login|refresh|logout)|admin\/(?:lessons|subjects|uploads(?:\/\d+\/process)?)|ask|agent\/chat|practice\/(?:generate|mcqs)|sessions(?:\/\d+\/(?:advance|submit|grade|answers\/\d+\/handwriting))?)$/,
  PUT: /^\/(?:admin\/lessons\/\d+(?:\/publication)?|study-plan(?:\/tasks\/[a-z0-9-]+)?|sessions\/\d+\/answers\/\d+|lessons\/\d+\/(?:progress|studio|notes\/(?:short|medium|detailed)))$/,
};

const bodyLimit = 9 * 1024 * 1024;

async function limitedBody(body: ReadableStream<Uint8Array> | null, limit: number): Promise<ArrayBuffer | null> {
  if (!body) return new ArrayBuffer(0);
  const reader = body.getReader();
  const parts: Uint8Array[] = [];
  let size = 0;
  try {
    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      size += value.byteLength;
      if (size > limit) {
        await reader.cancel().catch(() => undefined);
        return null;
      }
      parts.push(value);
    }
  } finally {
    reader.releaseLock();
  }
  const result = new Uint8Array(size);
  let offset = 0;
  for (const part of parts) {
    result.set(part, offset);
    offset += part.byteLength;
  }
  return result.buffer;
}

async function proxy(request: NextRequest, context: Context) {
  const { slug } = await context.params;
  const path = "/" + slug.join("/");
  const method = request.method as keyof typeof routes;
  const notesFigure = method === "GET" && /^\/lessons\/\d+\/figure\/(?:page\/\d+|notes\/\d+\/\d+)$/.test(path);
  const booklet = /^\/sessions\/\d+\/booklet$/;
  const bookletRoute = ((method === "GET" || method === "PUT") && booklet.test(path))
    || (method === "GET" && /^\/sessions\/\d+\/booklet\/(?:scheme|questions)$/.test(path))
    || (method === "POST" && /^\/sessions\/\d+\/booklet\/review$/.test(path))
    || ((method === "GET" || method === "POST")
      && /^\/sessions\/\d+\/booklet\/recovery\/\d+(?:\/scan\/\d+)?$/.test(path));
  const recovery = (method === "GET" || method === "POST") && /^\/sessions\/\d+\/recovery\/\d+$/.test(path);
  const readiness = (method === "GET" && path === "/readiness")
    || ((method === "GET" || method === "POST") && /^\/readiness\/\d+$/.test(path));
  const staffAuth = (method === "GET" && /^\/auth\/(?:teacher|admin)\/me$/.test(path))
    || (method === "POST" && /^\/auth\/(?:teacher|admin)\/(?:login|refresh|logout)$/.test(path));
  const tuition = ((method === "GET" || method === "POST") && path === "/tuition/classes")
    || (method === "GET" && /^\/tuition\/classes\/\d+\/homework$/.test(path))
    || (method === "POST" && /^\/tuition\/classes\/\d+\/(?:homework\/\d+|assignments\/\d+\/homework)$/.test(path))
    || (method === "GET" && /^\/tuition\/classes\/\d+\/assignments\/\d+\/report$/.test(path))
    || ((method === "GET" || method === "POST") && /^\/tuition\/classes\/\d+\/assignments$/.test(path))
    || (method === "POST" && /^\/tuition\/classes\/\d+\/assignments\/\d+\/start$/.test(path))
    || (method === "POST" && /^\/tuition\/(?:join|classes\/\d+\/leave)$/.test(path))
    || (method === "PUT" && /^\/tuition\/classes\/\d+\/code$/.test(path));
  const billing = (method === "GET" && path === "/billing")
    || (method === "POST" && /^\/billing\/(?:checkout|notify|cancel)$/.test(path));
  const sprint = (method === "GET" && path === "/study-plan/report")
    || (method === "POST" && /^\/study-plan\/(?:sprint|mock|retest\/\d+\/\d+)$/.test(path));
  const skills = (method === "GET" || method === "POST") && /^\/skills\/(?:math|science|history)$/.test(path);
  const offline = method === "POST" && /^\/offline\/(?:packs\/\d+|sync)$/.test(path);
  if (!offline && !skills && !sprint && !billing && !tuition && !staffAuth && !notesFigure && !bookletRoute && !recovery && !readiness
    && !routes[method]?.test(path)) {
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
  const limit = method === "POST" && path === "/admin/uploads" ? 50_000_000 + 256 * 1024 : bodyLimit;
  if (method !== "GET" && Number(request.headers.get("content-length")) > limit) {
    return Response.json({ detail: "Request too large." }, { status: 413 });
  }
  let upstream: Response;
  try {
    const base = process.env.API_INTERNAL_URL ?? "http://127.0.0.1:8000";
    const url = new URL(path, base);
    url.search = request.nextUrl.search;
    const body = method !== "GET" ? await limitedBody(request.body, limit) : undefined;
    if (body === null) {
      return Response.json({ detail: "Request too large." }, { status: 413 });
    }
    upstream = await fetch(url, {
      method,
      headers: outbound,
      body,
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
