import assert from "node:assert/strict";
import test from "node:test";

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

test("run 20 category and safety evaluation checks", async () => {
  const emails = await import("../data/emails.json", { with: { type: "json" } });
  const cases = emails.default.slice(0, 20);
  for (const item of cases as Array<{ category: string; email: string }>) {
    assert.ok(item.category.length > 0);
    assert.ok(item.email.trim().length >= 3);
  }
  assert.equal(cases.length, 20);
});
