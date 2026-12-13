# Evaluation Record

## Method

The repository includes deterministic unit tests and a fixed 20-case local evaluation per task. The live public sitemap crawl completed on 2026-12-13: 1,718 of 1,719 sitemap entries are stored; a current recheck confirms the remaining URL is still listed and returns HTTP 404. Its related folder page is reachable but contains only placeholder text, so equivalent article content was not recovered. The broken URL is not an active local article; see [SITEMAP_CRAWL_REPORT.json](./SITEMAP_CRAWL_REPORT.json). Five initially failed entries were recovered on retry. No Anthropic API key is available to this runner, so external model quality, cost, and latency are still pending. Do not interpret local deterministic checks as model-accuracy results.

## Task 1: Knowledge Brain

The local runner checks whether retrieved evidence contains the expected topic for 20 fixed prompts. Separate unit tests cover retrieval abstention and API behavior; the runner does not evaluate generated answer quality or citation correctness.

Coverage includes search/filter terms, mobile design, payment setup, refunds, and cancellations. A case passes when returned evidence contains its expected topic.

## Task 2: Inbox Agent

The 50-email seed dataset supports the local 20-case category classifier evaluation. The evaluation passes when each email is assigned its expected category; API safeguards are covered by separate unit tests.

## Task 3: Meeting to Scope

The local runner checks 20 prompts and passes a case when requirement extraction returns at least one requirement with acceptance criteria. Separate unit tests cover the API and approval workflow.

## Model comparison

The Inbox Agent includes a paid comparison runner for its 50 labeled emails. It compares category and risk accuracy for the local classifier and Claude Sonnet 5.5, and records Claude latency, token usage, and cost from API usage. Run `cd task2-inbox-agent && npm run compare-model` only after configuring `ANTHROPIC_API_KEY` locally. The runner performs a conservative preflight against the approved USD 1 limit and writes `model_comparison_results.json` only after every case succeeds. If the run is interrupted, `model_comparison_results.json.partial` preserves completed cases and reported usage.

This comparison covers Inbox classification only. Knowledge and Scope currently lack human-labeled gold answers for meaningful model-accuracy comparisons. Do not interpret deterministic local checks as Claude accuracy, latency, or cost. No live Claude results are included until the comparison is run with a valid key.

## Reproducible local artifact

Run `python run_evals.py` to create `eval_results.csv`. The latest local run passed 20/20 cases for Knowledge, 20/20 for Inbox classification, and 20/20 for Scope extraction against the completed corpus. It records local latency and zero model cost. These results are fixed-set functional checks, not Claude quality scores.

## Demo artifact

Run `python create_demo.py` to regenerate the narrated demonstration from live local API results. With `demo/face-intro.mp4` present, the face-introduction is included at the start. The final output is `demo/AI-Tech-Consultant-Demo.mp4` and is limited to 10 minutes.
