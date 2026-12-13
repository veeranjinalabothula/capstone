# Submission Readiness

## Ready now

- One-folder-per-task repository structure
- One-command service startup
- Knowledge Brain API, seeded/resumable ingestion, citations, image references, escalation and update endpoints
- 50 realistic customer emails
- Strict-TypeScript Inbox Agent with typed input, review feedback and 20-consecutive-approval controls
- Python Scope Agent with staged transcript processing, feasibility checks, estimates, approval and follow-up comparison
- Required submission documents
- Automated unit tests for all three tasks
- Optional Claude adapters for Knowledge, Inbox, and structured meeting extraction
- Billable Inbox classification comparison runner for 50 labeled emails, with a USD 1 conservative preflight limit
- Dependency audit and health endpoints
- Narrated demo with the required 30-second face intro: [AI-Tech-Consultant-Demo.mp4](./demo/AI-Tech-Consultant-Demo.mp4)
- The 30-second face intro is separately available at [face-intro.mp4](./demo/face-intro.mp4).
- Automated demo generation: [create_demo.py](./create_demo.py)
- Completed public sitemap crawl and retry reconciliation: [SITEMAP_CRAWL_REPORT.json](./SITEMAP_CRAWL_REPORT.json). A current recheck confirms the source sitemap still lists one URL that returns HTTP 404. The broken URL is not stored as an active local article; its related folder page contains only placeholder text. Restoring or redirecting the source URL requires publisher-side access.

## Still requires human action

1. The live Inbox comparison has not yet been run because no Anthropic API key is configured. Configure the key locally, then run `cd task2-inbox-agent && npm run compare-model`; the runner compares local and Claude category/risk accuracy and records latency, token usage, and cost. This does not provide Claude accuracy metrics for Knowledge or Scope, which need human-labeled evaluation cases.
2. Keep the actual AI assistant conversation available for the live review. This repository's [AI_LOG.md](./AI_LOG.md) is a summary, not a transcript or a fake rejection story.
3. Git history in this copy contains real commits from one session, not commits spread over four days. Do not backdate or create false history.
4. Verify live hidden-test behavior at the company submission URL or evaluator environment.

## Honest result

The repository includes code, passing local evaluations, a completed sitemap crawl report, and a refreshed 9:30 demo with the new face introduction and synchronized audio. It is ready as a local-only submission package. If the company explicitly requires real Claude comparisons, disclose that the live Inbox comparison is pending and that Knowledge/Scope model accuracy has not been measured; no model quality or cost results are fabricated. Also disclose that one sitemap URL returns 404 and the related folder page does not contain its article content.
