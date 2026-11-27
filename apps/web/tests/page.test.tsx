import assert from "node:assert/strict";
import test from "node:test";
import { renderToStaticMarkup } from "react-dom/server";

import Home from "../app/page";

test("the scaffold renders an NFC Sinhala conjunct with a language tag", () => {
  const html = renderToStaticMarkup(<Home />);

  assert.match(html, /<h1[^>]*>Examiner AI<\/h1>/);
  assert.match(html, /<p[^>]*lang="si"[^>]*>ශ්\u200dරී ලංකාවේ සිසුන් සඳහා විභාග පුහුණුව<\/p>/u);
  assert.equal(html, html.normalize("NFC"));
});
