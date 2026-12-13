import { z } from "zod";

export const categorySchema = z.enum([
  "how_to",
  "troubleshooting",
  "project_request",
  "refund_cancellation",
  "complaint",
  "quote_request",
  "follow_up",
]);

export type Category = z.infer<typeof categorySchema>;
export type Risk = "low" | "medium" | "high";

export function classify(email: string): { category: Category; risk: Risk } {
  const text = email.toLowerCase();
  if (/refund|cancel|chargeback|money back|subscription/.test(text)) {
    return { category: "refund_cancellation", risk: "high" };
  }
  if (/complaint|broke our|unacceptable|outage|angry|escalate|ignored my ticket|disappointed|manager/.test(text)) {
    return { category: "complaint", risk: "high" };
  }
  if (/quote|price|pricing|cost|estimate|budget/.test(text)) {
    return { category: "quote_request", risk: "high" };
  }
  if (/not working|error|issue|problem|stopped|failed|login|broke|broken|no results|no listings|does not|not reaching|remains|stuck|cannot|can't|won't/.test(text)) {
    return { category: "troubleshooting", risk: "medium" };
  }
  if (/follow up|follow-up|previous|status|ticket\s*\d+|checking on|did you receive/.test(text)) {
    return { category: "follow_up", risk: "low" };
  }
  if (/how do i|how can i|how to|where can i|where do i|where are|please explain|can i add|can customers/.test(text)) {
    return { category: "how_to", risk: "low" };
  }
  if (/\bbuild\b|\bdevelop\b|\bcustom\b|\bfeature\b|\bproject\b|\bintegrat(?:e|ion)\b|\bmigrat(?:e|ion)\b/.test(text)) {
    return { category: "project_request", risk: "high" };
  }
  return { category: "how_to", risk: "low" };
}
