# Design

## Problem and chosen scope

Product knowledge, customer email replies, and meeting-to-proposal work are slow because facts, policy, and approved scope are stored in different places. This project turns each activity into a separate service while preserving human approval. It starts with seeded public-product knowledge so the complete demo works offline.

Features retained: sitemap-aware ingestion, resumable jobs, article and image references, grounded chat and escalation, 50 realistic emails, typed inbox drafts, feedback and 20-approval autonomy controls, staged meeting analysis, scope estimates, follow-up diffs, and approval history.

Features dropped for the demo: live Gmail delivery, database migration infrastructure, proprietary help-center authentication, and real model billing. These are configurable integration boundaries rather than hidden requirements.

## Architecture

```text
Knowledge Brain (Python/FastAPI)
        ^
        | HTTP API
        |
Inbox Agent (TypeScript/Node) ----> Human review

Knowledge Brain (Python/FastAPI)
        ^
        | HTTP API
        |
Meeting Scope (Python/FastAPI) ---> Approved baseline -> Client proposal
```

Task 2 and Task 3 call `/query`; neither owns retrieval or copies Knowledge Brain code.

## Agent design and model choices

The Knowledge Brain uses lexical retrieval over SQLite chunks and a seeded local corpus. Its confidence comes from overlap with retrieved evidence, not from an invented model score. The Inbox Agent performs deterministic category routing and model-shaped structured drafts behind one integration boundary. The Scope system runs one Transcript Analyst stage, a distinct feasibility stage, a scope/estimation stage, and a proposal-output stage.

Claude is the intended central production model. The implementation keeps provider calls optional and demonstrates provider-independent fallback behavior. Small Claude models should be tested for classification and drafting; a more capable Claude model should be tested for scope extraction. Fair model selection requires repeated controlled cases, so the repository reports pending external model results rather than fabricating scores.

## Reliability and next steps

Every downstream action that has a commercial or financial consequence requires human approval. The Inbox Agent prevents autonomous sending for refund, complaint, quote, and project categories. The Scope service releases nothing until a version is approved. Failures are visible; knowledge outages produce explicit unavailable states.

Next production steps are real Claude adapters, live sitemap crawling, vector retrieval and image multimodality, Gmail or Outlook integration, signed audit events, authorization, and replacement of lexical retrieval with measured embeddings.
