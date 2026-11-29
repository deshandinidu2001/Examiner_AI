import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";
import { NextRequest } from "next/server";

import Home from "../app/page";
import { POST } from "../app/api/[...slug]/route";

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
