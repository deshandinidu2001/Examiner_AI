import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { NextRequest } from "next/server";

import Home from "../app/page";
import { GET, POST } from "../app/api/[...slug]/route";

test("sign in renders local language and password controls", () => {
  const html = renderToStaticMarkup(<Home />);
  assert.match(html, /<h1[^>]*>Examiner AI<\/h1>/);
  assert.match(html, /lang="si"[^>]*>සිංහල/);
  assert.match(html, /current-password/);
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

test("the proxy forwards only the supported staff authentication routes", async context => {
  const cookie = "examiner_teacher_refresh=synthetic; Path=/; HttpOnly; SameSite=lax";
  context.mock.method(globalThis, "fetch", async (url: URL, init: RequestInit) => {
    assert.equal(url.pathname, "/auth/teacher/refresh");
    assert.equal(new Headers(init.headers).get("cookie"), "examiner_teacher_refresh=fixture");
    return Response.json({ account: { role: "teacher" } }, { headers: { "Set-Cookie": cookie } });
  });
  const post = (portal: string, action: string) => {
    const slug = ["auth", portal, action];
    return POST(new NextRequest(`http://localhost:8480/api/${slug.join("/")}`, {
      method: "POST", headers: { Cookie: "examiner_teacher_refresh=fixture" },
    }), { params: Promise.resolve({ slug }) });
  };

  const response = await post("teacher", "refresh");
  assert.equal(response.status, 200);
  assert.deepEqual(response.headers.getSetCookie(), [cookie]);
  assert.equal((await post("teacher", "register")).status, 404);
  assert.equal((await post("staff", "refresh")).status, 404);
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

test("lesson reader forwards the authenticated page request", async context => {
  context.mock.method(globalThis, "fetch", async (url: URL, init: RequestInit) => {
    assert.equal(url.pathname, "/lessons/71/figure/reading/1");
    assert.equal(new Headers(init.headers).get("authorization"), "Bearer fixture");
    return new Response("page", { headers: { "Content-Type": "image/png" } });
  });
  const slug = ["lessons", "71", "figure", "reading", "1"];
  const response = await GET(new NextRequest("http://localhost:8400/api/" + slug.join("/"), {
    headers: { Authorization: "Bearer fixture" },
  }), { params: Promise.resolve({ slug }) });
  assert.equal(response.status, 200);
  assert.equal(await response.text(), "page");
});
