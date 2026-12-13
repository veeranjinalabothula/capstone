import assert from "node:assert/strict";
import test from "node:test";
import { classify } from "../src/classifier.js";

test("seed email file contains at least 50 cases", async () => {
  const emails = await import("../data/emails.json", { with: { type: "json" } });
  assert.ok(emails.default.length >= 50);
});

test("email categories cover all required categories", async () => {
  const emails = await import("../data/emails.json", { with: { type: "json" } });
  const categories = new Set(emails.default.map((item: { category: string }) => item.category));
  for (const category of ["how_to", "troubleshooting", "project_request", "refund_cancellation", "complaint", "quote_request", "follow_up"]) {
    assert.ok(categories.has(category));
  }
});

test("classifies the 20-case evaluation set against expected categories", async () => {
  const emails = await import("../data/emails.json", { with: { type: "json" } });
  const cases = emails.default.slice(0, 20);
  let correct = 0;
  for (const item of cases as Array<{ category: string; email: string }>) {
    assert.ok(item.email.trim().length >= 3);
    if (classify(item.email).category === item.category) {
      correct += 1;
    }
  }
  assert.equal(cases.length, 20);
  assert.ok(correct >= 18, `Expected at least 18/20 correct, got ${correct}`);
});
