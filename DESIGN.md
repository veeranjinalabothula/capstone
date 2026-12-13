# Design

## Goals and scope

The project demonstrates three connected workflows:

1. Answer product questions using indexed support evidence.
2. Classify customer emails and prepare evidence-backed reply drafts.
3. Turn meeting transcripts into reviewable project scopes and estimates.

The services are designed for a local capstone demo, not production deployment. They preserve human review for uncertain or consequential actions and use deterministic local fallbacks when a Claude API key is unavailable.

## System architecture

```text
Browser / demo client
    |
    +-- Knowledge Brain :8001 (Python / FastAPI)
    |       SQLite articles, chunks, ingestion jobs, escalations
    |
    +-- Inbox Agent :3000 (TypeScript / Express)
    |       Local classifier, drafts and feedback in memory
    |       |                         |
    |       +-- HTTP /query ----------+--> Knowledge Brain
    |       +-- optional Claude call for reply drafting
    |
    +-- Meeting to Scope :8002 (Python / FastAPI)
            SQLite projects, transcripts and versions
            |                         |
            +-- HTTP /query ----------+--> Knowledge Brain
            +-- optional Claude requirement extraction
```

`run_all.py` starts all three services on loopback addresses. The Inbox Agent and Meeting to Scope service use the Knowledge Brain as their shared source of product evidence; they do not maintain a second retrieval implementation.

## Components and ownership

| Component | Responsibility | State and storage |
|---|---|---|
| Knowledge Brain | Sitemap ingestion, lexical retrieval, citations, image references, insufficiency handling and escalations | SQLite tables for articles, chunks, ingestion jobs and escalations; four curated seed articles |
| Inbox Agent | Email category/risk classification, Knowledge Brain lookup, reply drafting, review feedback and simulated send actions | Fifty labeled seed emails in JSON; drafts, feedback and autonomy counters are in memory and reset on process restart |
| Meeting to Scope | Transcript chunking, requirement extraction, evidence-based feasibility, estimates, versioning, follow-up comparison and approval | SQLite tables for projects, transcripts and scope versions |

### Knowledge Brain

The Knowledge Brain exposes health, query, escalation and ingestion endpoints. It indexes the public support sitemap into SQLite and uses lexical token overlap to rank article evidence. The confidence value is a retrieval score, not a calibrated probability or model-quality score.

If evidence is insufficient, `/query` returns an explicit `insufficient_evidence` result and opens an escalation rather than inventing an answer. The current crawl stored 1,718 of 1,719 sitemap entries. One listed URL returns HTTP 404; its related folder page contains only placeholder text, so equivalent article content was not recovered. Four curated articles are included as seeds.

### Inbox Agent

The Inbox Agent classifies category and risk locally, queries the Knowledge Brain, and drafts a response. If a valid API key is available and the evidence is sufficient, it can ask Claude to draft the reply; otherwise it uses the deterministic local reply builder.

Refund, complaint, quote and project-request emails require human approval. The send endpoint is simulated and does not deliver email. Twenty consecutive unchanged low-risk approvals can mark an eligible category as autonomous, but the service's feedback and autonomy state are in memory, not durable storage.

The `compare-model` runner is separate from the demo API. It compares category and risk accuracy for the local classifier and Claude Sonnet 5.5 on all 50 labeled seed emails, and records Claude latency, token usage and usage-based cost. It has a conservative estimated USD 1 ceiling. It requires `ANTHROPIC_API_KEY` and writes `model_comparison_results.json` only after a complete run; interrupted runs leave a `.partial` report. The live comparison has not yet been run.

### Meeting to Scope

The Scope service stores transcript submissions and generated versions in SQLite. It chunks long transcripts, extracts and deduplicates requirements, checks each requirement against the Knowledge Brain, estimates work, and records a version as `pending_approval`.

An approved version becomes the baseline for later follow-up comparisons. Approval and rejection are recorded in SQLite. The send endpoint rejects unapproved versions and only simulates delivery after approval.

## Model use and fallback behavior

The default optional model is Claude Sonnet 5.5; `ANTHROPIC_MODEL` can select another supported model, while `SCOPE_ANTHROPIC_MODEL` can override it for Scope extraction. API calls use the Anthropic Messages API. The key must be configured locally and must never be committed or pasted into chat.

Without a key, Knowledge answers from retrieved article content, Inbox uses its local reply builder, and Scope uses rule-based extraction. On provider errors, the current adapters can also fall back to local behavior. The regular service responses do not consistently identify which provider produced a response, so they are not proof of Claude usage. Only the dedicated comparison report records model, token usage, latency and cost.

## API surface

| Service | Main routes |
|---|---|
| Knowledge Brain | `GET /health`, `POST /query`, `POST /escalations`, `POST /escalations/{id}/resolve`, `POST /ingestion/run`, `GET /ingestion/status`, `GET /escalations` |
| Inbox Agent | `GET /health`, `GET /emails/seed`, `POST /drafts`, `POST /drafts/{id}/send`, `POST /feedback`, `GET /autonomy`, `GET /feedback` |
| Meeting to Scope | `GET /health`, `POST /projects`, `POST /meetings/analyze`, version approve/reject/send routes, `GET /projects/{id}/versions` |

The browser interfaces are small demonstration clients served by each application. Request bodies are validated with Pydantic or Zod.

## Evaluation and evidence

- Unit tests cover Knowledge (4), Scope (5) and Inbox (6) cases in the current repository.
- `run_evals.py` checks fixed local sets of 20 cases per task. These are deterministic functional checks, not Claude model scores.
- The Inbox model comparison has a labeled 50-email set. Knowledge and Scope do not yet have human-labeled gold answers for reliable Claude accuracy comparisons.
- The demo video is 9 minutes 30 seconds and is generated from saved local API results. It does not contain live Claude metrics.
- The current crawl report and evaluation details are in [SITEMAP_CRAWL_REPORT.json](./SITEMAP_CRAWL_REPORT.json) and [EVALS.md](./EVALS.md).

## Security and production boundaries

This is a local demo: services bind to loopback when started with `run_all.py`, authentication and authorization are not implemented, and the Python APIs allow cross-origin requests. Inbox and Scope send operations are simulated; no real customer email or proposal is delivered. Inbox feedback and autonomy state are not persistent.

Production work would require authentication, authorization, durable Inbox state, real delivery integrations, database migrations, durable audit events, production-grade observability, and human-labeled evaluation sets for every model-assisted workflow. Further retrieval work could include measured embeddings and image understanding; those are not part of the current implementation.
