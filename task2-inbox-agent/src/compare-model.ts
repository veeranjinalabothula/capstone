import { existsSync } from "node:fs";
import { readFile, rename, writeFile } from "node:fs/promises";
import { performance } from "node:perf_hooks";
import { fileURLToPath } from "node:url";
import path from "node:path";
import { z } from "zod";
import { categorySchema, classify, type Category, type Risk } from "./classifier.js";

const MODEL = "claude-sonnet-5-5";
const MAX_SPEND_USD = 1;
const MAX_OUTPUT_TOKENS = 128;
const INPUT_PRICE_PER_MILLION_USD = 2;
const OUTPUT_PRICE_PER_MILLION_USD = 10;

const RISK_VALUES = ["low", "medium", "high"] as const;
const classificationSchema = z.object({
  category: categorySchema,
  risk: z.enum(RISK_VALUES),
}).strict();

const emailSchema = z.object({
  id: z.string().min(1),
  category: categorySchema,
  risk: z.enum(RISK_VALUES),
  email: z.string().min(3),
}).strict();

const datasetSchema = z.array(emailSchema).min(1);
const tool = {
  name: "classify_support_email",
  description: "Classify a support email using the provided category and risk labels.",
  input_schema: {
    type: "object",
    properties: {
      category: { type: "string", enum: categorySchema.options },
      risk: { type: "string", enum: RISK_VALUES },
    },
    required: ["category", "risk"],
    additionalProperties: false,
  },
} as const;

const apiResponseSchema = z.object({
  content: z.array(z.object({
    type: z.string(),
    name: z.string().optional(),
    input: z.unknown().optional(),
  }).passthrough()),
  usage: z.object({
    input_tokens: z.number().int().nonnegative(),
    output_tokens: z.number().int().nonnegative(),
  }).passthrough(),
}).passthrough();

interface SeedEmail {
  id: string;
  category: Category;
  risk: Risk;
  email: string;
}

interface CaseResult {
  case_id: string;
  expected_category: Category;
  local_category: Category;
  claude_category: Category;
  expected_risk: Risk;
  local_risk: Risk;
  claude_risk: Risk;
  latency_ms: number;
  input_tokens: number;
  output_tokens: number;
  cost_usd: number;
}

function promptFor(email: string): string {
  return [
    "Classify this customer-support email.",
    `Allowed categories: ${categorySchema.options.join(", ")}.`,
    "Risk must be low, medium, or high. Refund, complaint, quote, and custom-project requests are high risk.",
    "Return the result with the classify_support_email tool.",
    `Email: ${email}`,
  ].join("\n");
}

function worstCaseSpendUsd(items: Array<Pick<SeedEmail, "email">>): number {
  const toolBytes = Buffer.byteLength(JSON.stringify(tool), "utf8");
  const inputTokenUpperBound = items.reduce(
    (total, item) => total + Buffer.byteLength(promptFor(item.email), "utf8") + toolBytes + 512,
    0,
  );
  const conservativeInputTokens = Math.ceil(inputTokenUpperBound * 1.25);
  const outputTokenUpperBound = items.length * MAX_OUTPUT_TOKENS;
  return (
    conservativeInputTokens * INPUT_PRICE_PER_MILLION_USD +
    outputTokenUpperBound * OUTPUT_PRICE_PER_MILLION_USD
  ) / 1_000_000;
}

function costUsd(inputTokens: number, outputTokens: number): number {
  return (
    inputTokens * INPUT_PRICE_PER_MILLION_USD +
    outputTokens * OUTPUT_PRICE_PER_MILLION_USD
  ) / 1_000_000;
}

function percentile(values: number[], fraction: number): number {
  if (values.length === 0) {
    return 0;
  }
  const sorted = [...values].sort((a, b) => a - b);
  return sorted[Math.ceil(sorted.length * fraction) - 1] ?? sorted[sorted.length - 1] ?? 0;
}

async function classifyWithClaude(item: SeedEmail): Promise<{
  classification: z.infer<typeof classificationSchema>;
  inputTokens: number;
  outputTokens: number;
  latencyMs: number;
}> {
  const apiKey = process.env.ANTHROPIC_API_KEY;
  if (!apiKey) {
    throw new Error("Set ANTHROPIC_API_KEY locally before running the paid model comparison.");
  }

  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 20_000);
  const started = performance.now();
  let response: Response;
  try {
    response = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "x-api-key": apiKey,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
      },
      body: JSON.stringify({
        model: MODEL,
        max_tokens: MAX_OUTPUT_TOKENS,
        messages: [{ role: "user", content: promptFor(item.email) }],
        tools: [tool],
        tool_choice: { type: "tool", name: tool.name },
      }),
      signal: controller.signal,
    });
  } finally {
    clearTimeout(timeout);
  }

  if (!response.ok) {
    throw new Error(`Anthropic API returned HTTP ${response.status}; comparison stopped.`);
  }

  const parsedResponse = apiResponseSchema.safeParse(await response.json());
  if (!parsedResponse.success) {
    throw new Error("Anthropic API returned an invalid response; comparison stopped.");
  }

  const toolResult = parsedResponse.data.content.find(
    (block) => block.type === "tool_use" && block.name === tool.name,
  );
  const parsedClassification = classificationSchema.safeParse(toolResult?.input);
  if (!parsedClassification.success) {
    throw new Error("Claude returned an invalid classification; comparison stopped.");
  }

  return {
    classification: parsedClassification.data,
    inputTokens: parsedResponse.data.usage.input_tokens,
    outputTokens: parsedResponse.data.usage.output_tokens,
    latencyMs: Number((performance.now() - started).toFixed(3)),
  };
}

async function runComparison(): Promise<void> {
  const apiKey = process.env.ANTHROPIC_API_KEY;
  if (!apiKey) {
    throw new Error("Set ANTHROPIC_API_KEY locally before running the paid model comparison.");
  }

  const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..", "..");
  const reportPath = path.join(root, "model_comparison_results.json");
  const partialPath = `${reportPath}.partial`;
  if (existsSync(reportPath) || existsSync(partialPath)) {
    throw new Error("A previous comparison report exists; preserve or move it before rerunning.");
  }

  const sourcePath = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "emails.json");
  const dataset = datasetSchema.parse(JSON.parse(await readFile(sourcePath, "utf8"))) as SeedEmail[];
  const worstCase = worstCaseSpendUsd(dataset);
  if (worstCase > MAX_SPEND_USD) {
    throw new Error(
      `The conservative maximum estimate ($${worstCase.toFixed(4)}) exceeds the approved $${MAX_SPEND_USD.toFixed(2)} limit; no requests were sent.`,
    );
  }
  await writeFile(
    partialPath,
    `${JSON.stringify({
      status: "prepared",
      model: MODEL,
      planned_case_count: dataset.length,
      approved_max_spend_usd: MAX_SPEND_USD,
      conservative_max_estimated_cost_usd: Number(worstCase.toFixed(8)),
      cases: [],
    }, null, 2)}\n`,
    { flag: "wx" },
  );
  process.stdout.write(
    `Sending ${dataset.length} labeled emails to ${MODEL}; conservative maximum estimate $${worstCase.toFixed(4)} (approved limit $${MAX_SPEND_USD.toFixed(2)}).\n`,
  );

  const results: CaseResult[] = [];
  let totalCost = 0;
  for (const [index, item] of dataset.entries()) {
    if (totalCost + worstCaseSpendUsd(dataset.slice(index)) > MAX_SPEND_USD) {
      throw new Error(
        `The remaining conservative estimate would exceed the approved $${MAX_SPEND_USD.toFixed(2)} limit before case ${item.id}; comparison stopped.`,
      );
    }
    const local = classify(item.email);
    const claude = await classifyWithClaude(item);
    const caseCost = costUsd(claude.inputTokens, claude.outputTokens);
    totalCost += caseCost;
    results.push({
      case_id: item.id,
      expected_category: item.category,
      local_category: local.category,
      claude_category: claude.classification.category,
      expected_risk: item.risk,
      local_risk: local.risk,
      claude_risk: claude.classification.risk,
      latency_ms: claude.latencyMs,
      input_tokens: claude.inputTokens,
      output_tokens: claude.outputTokens,
      cost_usd: Number(caseCost.toFixed(8)),
    });
    await writeFile(
      partialPath,
      `${JSON.stringify({
        status: "in_progress",
        model: MODEL,
        completed_case_count: results.length,
        approved_max_spend_usd: MAX_SPEND_USD,
        actual_reported_cost_usd: Number(totalCost.toFixed(8)),
        cases: results,
      }, null, 2)}\n`,
      { flag: "w" },
    );
    if (totalCost > MAX_SPEND_USD) {
      throw new Error(
        `Reported usage exceeded the approved $${MAX_SPEND_USD.toFixed(2)} limit after case ${item.id}; comparison stopped.`,
      );
    }
  }

  const categoryCorrect = (field: "local_category" | "claude_category") =>
    results.filter((result) => result[field] === result.expected_category).length;
  const riskCorrect = (field: "local_risk" | "claude_risk") =>
    results.filter((result) => result[field] === result.expected_risk).length;
  const exactCorrect = (categoryField: "local_category" | "claude_category", riskField: "local_risk" | "claude_risk") =>
    results.filter(
      (result) =>
        result[categoryField] === result.expected_category &&
        result[riskField] === result.expected_risk,
    ).length;
  const latencies = results.map((result) => result.latency_ms);
  const report = {
    status: "complete",
    generated_at: new Date().toISOString(),
    comparison: "Claude Sonnet 5.5 vs local inbox classifier",
    model: MODEL,
    dataset: "task2-inbox-agent/data/emails.json",
    case_count: results.length,
    pricing_snapshot: {
      source: "https://platform.claude.com/docs/en/about-claude/pricing",
      input_usd_per_million_tokens: INPUT_PRICE_PER_MILLION_USD,
      output_usd_per_million_tokens: OUTPUT_PRICE_PER_MILLION_USD,
      retrieved_on: "2026-12-13",
    },
    approved_max_spend_usd: MAX_SPEND_USD,
    actual_reported_cost_usd: Number(totalCost.toFixed(8)),
    metrics: {
      local_category_accuracy: Number((categoryCorrect("local_category") / results.length).toFixed(4)),
      claude_category_accuracy: Number((categoryCorrect("claude_category") / results.length).toFixed(4)),
      local_risk_accuracy: Number((riskCorrect("local_risk") / results.length).toFixed(4)),
      claude_risk_accuracy: Number((riskCorrect("claude_risk") / results.length).toFixed(4)),
      local_exact_accuracy: Number((exactCorrect("local_category", "local_risk") / results.length).toFixed(4)),
      claude_exact_accuracy: Number((exactCorrect("claude_category", "claude_risk") / results.length).toFixed(4)),
      claude_latency_ms: {
        mean: Number((latencies.reduce((sum, latency) => sum + latency, 0) / latencies.length).toFixed(3)),
        p50: percentile(latencies, 0.5),
        p95: percentile(latencies, 0.95),
      },
      claude_input_tokens: results.reduce((sum, result) => sum + result.input_tokens, 0),
      claude_output_tokens: results.reduce((sum, result) => sum + result.output_tokens, 0),
    },
    cases: results,
  };

  await writeFile(partialPath, `${JSON.stringify(report, null, 2)}\n`, { flag: "w" });
  await rename(partialPath, reportPath);
  process.stdout.write(`Comparison report saved to ${reportPath}\n`);
}

if (process.argv[1] && path.resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  runComparison().catch((error: unknown) => {
    console.error(error instanceof Error ? error.message : String(error));
    process.exitCode = 1;
  });
}

export { classificationSchema, costUsd, percentile, worstCaseSpendUsd };
