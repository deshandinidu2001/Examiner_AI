import assert from "node:assert/strict";
import { test } from "node:test";
import { contentLanguage, readingText, studyText } from "../app/lib/lesson-text";

test("reader cleanup preserves book titles, scientific terms and Sinhala joiners", () => {
  const original = "ශ්‍රී ලංකාව Voices from Ancient Sri Lanka ATP GIWIO";
  assert.equal(readingText(original, true), "ශ්‍රී ලංකාව Voices from Ancient Sri Lanka ATP");
  assert.equal(readingText("GIWIO", false), "GIWIO");
  assert.equal(contentLanguage("ජලයේ ගුණ", "mixed"), "si");
  assert.equal(contentLanguage("Water cycle", "en"), "en");
});

test("study material rejects OCR debris, generic directions and mismatched languages", () => {
  assert.equal(studyText("Read the chapter and use the original textbook for examples and exercises.", "en"), undefined);
  assert.equal(studyText("SSSIPOTIO - 46:50", "si", true), undefined);
  assert.equal(studyText("ජලය ද්‍රවයකි.", "en"), undefined);
  assert.equal(studyText("ජලයට H2O සූත්‍රය යෙදේ.", "si", true), "ජලයට H2O සූත්‍රය යෙදේ.");
});
