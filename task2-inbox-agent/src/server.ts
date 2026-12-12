import express, { type Request, type Response } from "express";
import { z } from "zod";
import { readFile } from "node:fs/promises";
import { fileURLToPath } from "node:url";
import path from "node:path";

const app = express();
app.use(express.json({ limit: "1mb" }));

const knowledgeUrl = process.env.KNOWLEDGE_URL ?? "http://127.0.0.1:8001";

const categorySchema = z.enum([
  "how_to",
  "troubleshooting",
  "project_request",
  "refund_cancellation",
  "complaint",
  "quote_request",
  "follow_up",
]);

type Category = z.infer<typeof categorySchema>;
type Risk = "low" | "medium" | "high";

const draftRequestSchema = z.object({
  email: z.string().trim().min(3).max(20_000),
  subject: z.string().trim().max(500).optional(),
  customerName: z.string().trim().max(200).optional(),
});

const feedbackSchema = z.object({
  emailId: z.string().min(1),
  finalText: z.string().min(1).max(20_000),
  outcome: z.enum(["approve", "edit_send", "reject"]),
  reason: z.string().max(1000).optional(),
});

interface Source {
  title: string;
  url: string;
  relevance: number;
  excerpt: string;
}

interface KnowledgeResponse {
  answer: string;
  status: "answered" | "insufficient_evidence";
  sources: Source[];
  confidence: number;
  needs_human: boolean;
  escalation_id: string | null;
}

interface Draft {
  id: string;
  category: Category;
  summary: string;
  reply: string;
  evidence: Source[];
  risk: Risk;
  approvalRequired: boolean;
  knowledgeStatus: KnowledgeResponse["status"];
  generatedAt: string;
  promptVersion: string;
}

const drafts = new Map<string, Draft>();
const feedback: Array<Record<string, unknown>> = [];
const categoryStats = new Map<Category, { consecutive: number; total: number }>();
const autonomous = new Set<Category>();

function classify(email: string): { category: Category; risk: Risk } {
  const text = email.toLowerCase();
  if (/refund|cancel|chargeback|money back|subscription/.test(text)) {
    return { category: "refund_cancellation", risk: "high" };
  }
  if (/complaint|broken|unacceptable|outage|angry|escalate/.test(text)) {
    return { category: "complaint", risk: "high" };
  }
  if (/quote|price|pricing|cost|estimate|budget/.test(text)) {
    return { category: "quote_request", risk: "high" };
  }
  if (/build|develop|custom|feature|project|integration/.test(text)) {
    return { category: "project_request", risk: "high" };
  }
  if (/not working|error|issue|problem|stopped|failed|login|payment/.test(text)) {
    return { category: "troubleshooting", risk: "medium" };
  }
  if (/follow up|follow-up|previous|status|update|received/.test(text)) {
    return { category: "follow_up", risk: "low" };
  }
  return { category: "how_to", risk: "low" };
}

async function queryKnowledge(question: string): Promise<KnowledgeResponse> {
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 8_000);
  try {
    const response = await fetch(`${knowledgeUrl}/query`, {
      method: "POST",
      headers: { "content-type": "application/json" },
      body: JSON.stringify({ question, limit: 5 }),
      signal: controller.signal,
    });
    if (!response.ok) {
      throw new Error(`Knowledge Brain returned ${response.status}`);
    }
    return await response.json() as KnowledgeResponse;
  } finally {
    clearTimeout(timeout);
  }
}

function summaryFor(email: string): string {
  const firstSentence = email.replace(/\s+/g, " ").split(/[.!?]/)[0] ?? email;
  return firstSentence.slice(0, 180);
}

function makeReply(email: string, category: Category, knowledge: KnowledgeResponse): string {
  if (knowledge.status === "insufficient_evidence" || knowledge.needs_human) {
    return "Thank you for your message. I want to make sure I give you accurate information, so I am checking this with our product specialist. We will follow up here as soon as we have a verified answer.";
  }
  const greeting = "Thank you for reaching out.";
  if (category === "refund_cancellation") {
    return `${greeting} I understand you are asking about cancellation or a refund. Your request needs account review, so we will verify the billing status and applicable terms before confirming the outcome. Please do not share payment-card details by email.`;
  }
  if (category === "complaint") {
    return `${greeting} I am sorry this experience has caused disruption. Please send the affected URL, the date and time of the issue, and screenshots if available. Our team will investigate and provide a confirmed next step.`;
  }
  if (category === "quote_request" || category === "project_request") {
    return `${greeting} Based on your request, we need to clarify the exact deliverables and acceptance criteria before a reliable estimate. Our product knowledge indicates: ${knowledge.answer}`;
  }
  return `${greeting} ${knowledge.answer}`;
}

async function generateReplyWithClaude(
  email: string,
  category: Category,
  knowledge: KnowledgeResponse,
): Promise<string | null> {
  const apiKey = process.env.ANTHROPIC_API_KEY;
  if (!apiKey || knowledge.status !== "answered" || knowledge.needs_human) {
    return null;
  }
  const sources = knowledge.sources
    .map((source) => `${source.title} (${source.url}): ${source.excerpt}`)
    .join("\n");
  const prompt =
    "Write a concise, professional customer-support reply in a neutral company voice. " +
    "Use only the supplied evidence. Do not promise refunds, prices, delivery dates, or technical changes. " +
    "Return only the reply text.\n\n" +
    `Category: ${category}\nEvidence:\n${sources}\nCustomer email:\n${email}`;
  const controller = new AbortController();
  const timeout = setTimeout(() => controller.abort(), 20_000);
  try {
    const response = await fetch("https://api.anthropic.com/v1/messages", {
      method: "POST",
      headers: {
        "x-api-key": apiKey,
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
      },
      body: JSON.stringify({
        model: process.env.ANTHROPIC_MODEL ?? "claude-sonnet-4-20250514",
        max_tokens: 700,
        messages: [{ role: "user", content: prompt }],
      }),
      signal: controller.signal,
    });
    if (!response.ok) {
      return null;
    }
    const payload = await response.json() as {
      content?: Array<{ type?: string; text?: string }>;
    };
    return payload.content
      ?.filter((block) => block.type === "text")
      .map((block) => block.text ?? "")
      .join("")
      .trim() || null;
  } catch {
    return null;
  } finally {
    clearTimeout(timeout);
  }
}

app.get("/health", (_request: Request, response: Response) => {
  response.json({ status: "ok", autonomy: Object.fromEntries(autonomous.entries()) });
});

app.get("/emails/seed", async (_request: Request, response: Response) => {
  try {
    const filePath = path.join(path.dirname(fileURLToPath(import.meta.url)), "..", "data", "emails.json");
    const text = await readFile(filePath, "utf8");
    response.type("application/json").send(text);
  } catch {
    response.status(404).json({ error: "Seed email file not found" });
  }
});

app.post("/drafts", async (request: Request, response: Response) => {
  const parsed = draftRequestSchema.safeParse(request.body);
  if (!parsed.success) {
    response.status(400).json({ error: "Invalid email", details: parsed.error.flatten() });
    return;
  }
  const { category, risk } = classify(parsed.data.email);
  let knowledge: KnowledgeResponse;
  try {
    knowledge = await queryKnowledge(parsed.data.email);
  } catch {
    response.status(503).json({
      error: "Knowledge service unavailable",
      message: "The draft was not generated because product facts could not be verified.",
    });
    return;
  }
  const draft: Draft = {
    id: crypto.randomUUID(),
    category,
    summary: summaryFor(parsed.data.email),
    reply: await generateReplyWithClaude(parsed.data.email, category, knowledge) ??
      makeReply(parsed.data.email, category, knowledge),
    evidence: knowledge.sources,
    risk,
    approvalRequired: risk !== "low" || knowledge.needs_human || knowledge.status !== "answered",
    knowledgeStatus: knowledge.status,
    generatedAt: new Date().toISOString(),
    promptVersion: "inbox-draft-v1",
  };
  drafts.set(draft.id, draft);
  response.status(201).json(draft);
});

app.post("/drafts/:draftId/send", (request: Request, response: Response) => {
  const draftId = request.params.draftId;
  if (typeof draftId !== "string") {
    response.status(400).json({ error: "Draft ID is required" });
    return;
  }
  const draft = drafts.get(draftId);
  if (!draft) {
    response.status(404).json({ error: "Draft not found" });
    return;
  }
  if (draft.approvalRequired) {
    response.status(409).json({
      error: "Human approval required",
      reason: "The category or evidence requires manual review.",
    });
    return;
  }
  if (!autonomous.has(draft.category) && draft.risk !== "low") {
    response.status(409).json({
      error: "Approval required",
      reason: "Only low-risk drafts and 20-approved categories may be sent automatically.",
    });
    return;
  }
  response.json({
    sent: true,
    draftId: draft.id,
    mode: autonomous.has(draft.category) ? "autonomous" : "simulated_approved_send",
  });
});

app.post("/feedback", (request: Request, response: Response) => {
  const parsed = feedbackSchema.safeParse(request.body);
  if (!parsed.success) {
    response.status(400).json({ error: "Invalid feedback", details: parsed.error.flatten() });
    return;
  }
  const draft = drafts.get(parsed.data.emailId);
  if (!draft) {
    response.status(404).json({ error: "Draft not found" });
    return;
  }
  const unchanged = parsed.data.finalText.trim() === draft.reply.trim();
  const stat = categoryStats.get(draft.category) ?? { consecutive: 0, total: 0 };
  if (parsed.data.outcome === "approve" && unchanged && draft.risk === "low") {
    stat.consecutive += 1;
  } else {
    stat.consecutive = 0;
  }
  stat.total += 1;
  categoryStats.set(draft.category, stat);
  if (stat.consecutive >= 20 && !["refund_cancellation", "complaint", "quote_request", "project_request"].includes(draft.category)) {
    autonomous.add(draft.category);
  }
  feedback.push({
    emailId: parsed.data.emailId,
    category: draft.category,
    unchanged,
    outcome: parsed.data.outcome,
    reason: parsed.data.reason ?? null,
    promptVersion: draft.promptVersion,
    createdAt: new Date().toISOString(),
  });
  response.json({
    recorded: true,
    unchanged,
    consecutiveApproved: stat.consecutive,
    autonomousEligible: autonomous.has(draft.category),
  });
});

app.get("/autonomy", (_request: Request, response: Response) => {
  const stats = Object.fromEntries(
    Array.from(categoryStats.entries()).map(([category, value]) => [
      category,
      { ...value, eligible: autonomous.has(category) },
    ]),
  );
  response.json(stats);
});

app.get("/feedback", (_request: Request, response: Response) => {
  response.json(feedback);
});

app.get("/", (_request: Request, response: Response) => {
  response.type("html").send(`<!doctype html><html><head><meta charset="utf-8"><title>Inbox Agent</title><style>body{font-family:system-ui;margin:0;background:#f4f6fb}.wrap{max-width:1000px;margin:auto;padding:24px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}.card{background:white;border-radius:14px;padding:18px}textarea{width:100%;height:190px;border:1px solid #ccd4e3;border-radius:8px;padding:10px}button{border:0;border-radius:8px;background:#6758e7;color:white;padding:9px 13px;margin:4px}.muted{color:#64748b;font-size:14px}</style></head><body><div class="wrap"><h1>Inbox Agent</h1><div class="grid"><div class="card"><h3>Customer email</h3><textarea id="email"></textarea><br><button onclick="draft()">Create draft</button></div><div class="card"><h3>Review</h3><pre id="draft" class="muted"></pre><button onclick="approve()">Approve unchanged</button></div></div></div><script>let id=null;async function draft(){const r=await fetch('/drafts',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({email:document.getElementById('email').value})});const d=await r.json();id=d.id;document.getElementById('draft').textContent=JSON.stringify(d,null,2)}async function approve(){if(!id)return;const d=JSON.parse(document.getElementById('draft').textContent);await fetch('/feedback',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({emailId:id,finalText:d.reply,outcome:'approve'})});alert('Feedback recorded')}</script></body></html>`);
});

const port = Number(process.env.PORT ?? 3000);
app.listen(port, "127.0.0.1", () => {
  console.log(`Inbox Agent listening on http://127.0.0.1:${port}`);
});
