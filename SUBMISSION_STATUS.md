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
- Optional Claude adapters for Knowledge and Inbox
- Dependency audit and health endpoints
- Narrated screen demo video: [AI-Tech-Consultant-Demo.mp4](./demo/AI-Tech-Consultant-Demo.mp4)
- Automated demo generation: [create_demo.py](./create_demo.py)

## Still requires human action

1. Add a real 30-second face introduction to the existing 9:30 narrated [demo video](./demo/AI-Tech-Consultant-Demo.mp4). The screen portion is complete and already shows all three services and one failure case.
2. Run real public-sitemap ingestion and preserve the ingestion report.
3. Run real Claude model comparisons. Record model names, quality, cost and latency.
4. Use [AI_LOG.md](./AI_LOG.md) only for the actual coding-assistant prompts and rejected answer from the student's session. It must not be fabricated.
5. Add honest Git commits across the actual four-day period. Do not backdate or create false history.
6. Verify live hidden-test behavior at the company submission URL or evaluator environment.

## Honest result

The repository is submission-ready for code, tests and local demo. It is not final submission-ready until the physical demo video and live external measurements are added. No live model, live crawl or recording score is represented as completed.
