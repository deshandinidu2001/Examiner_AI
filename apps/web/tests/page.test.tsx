import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { NextRequest } from "next/server";

import Home from "../app/page";
import { GET, POST } from "../app/api/[...slug]/route";

test("the scaffold renders an NFC Sinhala conjunct with a language tag", () => {
  const html = renderToStaticMarkup(<Home />);

  assert.match(html, /<h1[^>]*>Examiner AI<\/h1>/);
  assert.match(html, /<p[^>]*lang="si"[^>]*>ශ්\u200dරී ලංකාවේ සිසුන් සඳහා විභාග පුහුණුව<\/p>/u);
  assert.equal(html, html.normalize("NFC"));
});

test("the same-origin proxy accepts the browser host when Next uses an internal URL", async (context) => {
  context.mock.method(globalThis, "fetch", async () => Response.json({ ok: true }));
  const route = { params: Promise.resolve({ slug: ["auth", "refresh"] }) };
  const request = (origin: string) => new NextRequest("http://localhost:3210/api/auth/refresh", {
    method: "POST",
    headers: { Host: "127.0.0.1:3210", Origin: origin },
  });
  assert.equal((await POST(request("http://127.0.0.1:3210"), route)).status, 200);
  assert.equal((await POST(request("http://localhost:9999"), route)).status, 403);
});

test("the proxy forwards the lecture topic subject filter and bearer token", async (context) => {
  context.mock.method(globalThis, "fetch", async (url: URL, init: RequestInit) => {
    assert.equal(url.pathname, "/exam/lecture-topics");
    assert.equal(url.searchParams.get("subject_id"), "2");
    assert.equal(new Headers(init.headers).get("authorization"), "Bearer fixture");
    return Response.json([]);
  });
  const response = await GET(new NextRequest("http://localhost:8300/api/exam/lecture-topics?subject_id=2", {
    headers: { Authorization: "Bearer fixture" },
  }), { params: Promise.resolve({ slug: ["exam", "lecture-topics"] }) });
  assert.equal(response.status, 200);
});
