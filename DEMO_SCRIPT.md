# 9:30 Narrated Demo Script

This script matches `demo/AI-Tech-Consultant-Demo.mp4`. The video contains a 30-second face introduction followed by narrated title cards generated from saved local API results. It is not a continuous screen recording of someone clicking through the applications.

## Before presenting

- Start the services from the repository root with `python run_all.py`.
- Confirm the Knowledge Brain, Inbox Agent, and Meeting to Scope health pages are available.
- The recorded API examples use the local fallback because no Anthropic key was configured when the demo was generated.
- The demo's final summary card reports current test counts and explicitly says the Claude comparison has not been run.
- Do not describe the deterministic local evaluations as Claude accuracy, latency, or cost results.
- The face introduction is already recorded; use the suggested wording only if it matches what you say on camera.

## Timed scenes and narration

### 0:00-0:30 — Introduction

**Visual:** Face camera.

**Say:**

> "Hello. My name is [your name]. This is a demo of the AI Tech Consultant capstone assignment. The project connects a Python Knowledge Brain, a strict TypeScript Inbox Agent, and a Python Meeting to Scope system."

### 0:30-1:40 — Knowledge Brain

**Visual:** Knowledge Brain title card with health status, article count, and API address.

**Say:**

> "First, the Knowledge Brain answers questions from indexed product evidence. It exposes a typed API and returns citations, confidence, image references, and a human-escalation path. The saved health result is OK and reports 1,722 active article rows, including the curated seed articles."

### 1:40-2:40 — Supported answer

**Visual:** Search question, answer status, and source count.

**Say:**

> "Here is a supported question about enabling website search filters. The answer explains where search settings are configured and mentions category, location, and custom-attribute filters. The saved API result is marked answered and includes three sources."

### 2:40-3:40 — Insufficient evidence and escalation

**Visual:** Unknown question, insufficient-evidence status, and human-escalation indicator.

**Say:**

> "Next is the failure case. The system receives a question about an unsupported topic, finds no reliable evidence, and marks the result as insufficient. It does not invent an answer; it flags the request for human review."

### 3:40-5:10 — Inbox Agent

**Visual:** How-to email category, risk, approval state, and evidence-backed draft.

**Say:**

> "The Inbox Agent classifies a how-to email as low risk, asks the Knowledge Brain for product evidence, and prepares a grounded reply. This example does not require approval. The inbox service reuses the Knowledge Brain rather than maintaining a separate product-knowledge source."

### 5:10-6:10 — Refund safety

**Visual:** Refund category, high-risk status, and approval-required state.

**Say:**

> "A refund request is classified as high risk and remains subject to human approval. The draft does not promise a refund or perform a billing action automatically. This keeps consequential customer decisions under human review."

### 6:10-7:20 — Meeting to Scope

**Visual:** Meeting A project, extracted requirements, estimated hours, and pending-approval status.

**Say:**

> "The Meeting to Scope system analyzes Meeting A and extracts three requirements covering website search, filters, and mobile experience. It estimates 22 likely hours and leaves the proposal pending approval. These are the saved local API results."

### 7:20-8:20 — Follow-up comparison

**Visual:** Meeting C follow-up counts for added, removed, modified, and potentially out-of-scope items.

**Say:**

> "The follow-up transcript is compared with the project baseline. In this saved example, no added, removed, modified, or potentially out-of-scope items were detected. The system keeps the project pending approval."

### 8:20-9:30 — Summary and limitations

**Visual:** Current test counts, local evaluation results, crawl status, and startup command.

**Say:**

> "The project includes the fifty-email dataset, transcripts, automated tests, local evaluation results, and one-command startup. The local fixed-set evaluations are not Claude model scores. A real Claude comparison has not yet been run. The sitemap crawl stored 1,718 of 1,719 URLs; the remaining URL returns HTTP 404, and its related folder page contains only placeholder text. This demonstration is generated from actual local API results."

## Recorded results and honest disclosures

- The final video is 9 minutes 30 seconds; the scene durations above total 570 seconds.
- The Knowledge result reports 1,722 active article rows, including four curated seed articles.
- The supported Knowledge answer has three sources; the unknown question is marked insufficient and needs human review.
- The saved how-to Inbox draft is low risk and does not require approval. The saved refund draft is high risk and does require approval.
- Meeting A produced three requirements and an estimate of 22 likely hours. The saved follow-up reported zero changes in all four change categories.
- The latest checked tests passed: Knowledge 4, Scope 5, and Inbox 6. The local evaluations passed 20/20 cases per task.
- The recorded sitemap crawl stored 1,718 of 1,719 entries. The remaining listed URL returns HTTP 404; its related folder page contains only placeholder text, and equivalent article content was not recovered.
- No live Claude quality, latency, or cost metrics are included. The Inbox comparison requires a locally configured Anthropic API key and has not been run.
