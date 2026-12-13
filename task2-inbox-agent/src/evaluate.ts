import { readFile } from "node:fs/promises";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { classify } from "./classifier.js";

interface SeedEmail {
  id: string;
  category: string;
  risk: string;
  email: string;
}

const dataset = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "emails.json");
const emails = JSON.parse(await readFile(dataset, "utf8")) as SeedEmail[];
const cases = emails.slice(0, 20).map((item) => {
  const started = performance.now();
  const actual = classify(item.email);
  const latencyMs = performance.now() - started;
  return {
    case_id: item.id,
    expected: item.category,
    actual: actual.category,
    passed: actual.category === item.category,
    latency_ms: Number(latencyMs.toFixed(3)),
  };
});

process.stdout.write(JSON.stringify({
  model: "local_rules",
  total: cases.length,
  passed: cases.filter((item) => item.passed).length,
  cases,
}));
