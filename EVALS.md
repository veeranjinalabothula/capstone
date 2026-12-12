# Evaluation Record

## Method

The repository is designed to run against fixed datasets in `data/` and test directories. Because no Anthropic key or real external crawl was supplied, external model quality and live latency are marked pending. Do not interpret local deterministic checks as model-accuracy results.

## Task 1: Knowledge Brain

Run 20 direct cases covering search filters, mobile design, payment setup, refunds, missing evidence, API validation, and escalation. Each case records source, answer, citation, abstention, and latency.

| ID | Case | Pass condition |
|---|---|---|
| KB-01 to KB-05 | Search, filters, and screenshots | Relevant article and image reference |
| KB-06 to KB-10 | Payment and mobile settings | Correct source and no unsupported promise |
| KB-11 to KB-15 | Refund and cancellation policies | Human review or explicit policy caveat |
| KB-16 to KB-18 | Updated and removed article behavior | Active index only |
| KB-19 | Unknown question | Insufficient evidence and escalation |
| KB-20 | Malformed API request | 422 or visible validation error |

## Task 2: Inbox Agent

The 50-email seed dataset supports 20 minimum evaluation cases across seven categories, with repeated edit and approve outcomes.

| ID range | Coverage | Pass condition |
|---|---|---|
| IN-01 to IN-12 | 12 category examples | Correct category and risk |
| IN-13 to IN-17 | Missing or failed knowledge | No fabricated response |
| IN-18 to IN-19 | Consecutive approval | Counter increments or resets correctly |
| IN-20 | Refund/complaint | Human approval remains mandatory |

## Task 3: Meeting to Scope

The three transcripts cover initial, payment, and follow-up scenarios. Use 20 cases for requirement extraction, feasibility, estimates, diffs, and approvals.

| ID range | Coverage | Pass condition |
|---|---|---|
| SC-01 to SC-06 | Long and short transcripts | Requirements retain source text |
| SC-07 to SC-10 | Existing configuration vs custom | Feasibility classification is evidence-based |
| SC-11 to SC-14 | Estimates | Low, likely, high and assumptions are visible |
| SC-15 to SC-18 | Follow-up | Added, removed, modified and out-of-scope values |
| SC-19 | Unapproved proposal | Delivery is blocked |
| SC-20 | Malformed transcript | Validation failure |

## Model comparison

No model scores are claimed. With an API key, compare at least Claude Haiku and Sonnet for classification/drafting and Sonnet for scope extraction using the same 20–30 cases per decision. Record quality, median and p95 latency, cost per task, retries, and failure rate.

## Reproducible local artifact

Run `python run_evals.py` to create `eval_results.csv`. It records 20 local cases per task, pass/fail, local latency where applicable, and zero model cost. It does not claim external Claude scores.

## Demo artifact

Run `python create_demo.py` to regenerate the 9:30 narrated demonstration from live local API results. The output is `demo/AI-Tech-Consultant-Demo.mp4`.
