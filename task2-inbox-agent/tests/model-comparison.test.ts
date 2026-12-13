import assert from "node:assert/strict";
import test from "node:test";
import { readFile } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { classificationSchema, costUsd, percentile, worstCaseSpendUsd } from "../src/compare-model.js";

const dataPath = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "emails.json");

test("comparison classification accepts only supported category and risk values", () => {
  assert.equal(classificationSchema.safeParse({ category: "how_to", risk: "low" }).success, true);
  assert.equal(classificationSchema.safeParse({ category: "unknown", risk: "low" }).success, false);
  assert.equal(classificationSchema.safeParse({ category: "how_to", risk: "urgent" }).success, false);
});

test("all labeled email cases fit the approved conservative cost ceiling", async () => {
  const emails = JSON.parse(await readFile(dataPath, "utf8")) as Array<{
    id: string;
    category: string;
    risk: string;
    email: string;
  }>;
  assert.equal(emails.length, 50);
  assert.ok(worstCaseSpendUsd(emails) < 1);
});

test("usage-based cost and latency percentile calculations are stable", () => {
  assert.equal(costUsd(1_000_000, 1_000_000), 12);
  assert.equal(percentile([30, 10, 20], 0.5), 20);
  assert.equal(percentile([], 0.95), 0);
});
