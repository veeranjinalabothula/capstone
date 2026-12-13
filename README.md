# AI Tech Consultant

AI Tech Consultant is a three-task capstone project: a Python Knowledge Brain, a strict-TypeScript inbox agent, and a Python meeting-to-scope system.

## Run

1. Create a virtual environment: `python -m venv .venv`.
2. Activate it (`.\.venv\Scripts\Activate.ps1` in Windows PowerShell or `source .venv/bin/activate` on macOS/Linux).
3. Install Python dependencies: `python -m pip install -r requirements.txt pytest`.
4. Install inbox dependencies: `cd task2-inbox-agent && npm install`.
5. From the repository root, start everything: `python run_all.py`.
6. Open Knowledge Brain at `http://127.0.0.1:8001`, Inbox at `http://127.0.0.1:3000`, and Scope at `http://127.0.0.1:8002`.

The launcher checks dependencies and ports, waits for each health endpoint, and stops its child processes on Ctrl+C. It will not terminate a process that already owns a service port.

## Test

- Launcher: from the repository root, run `python -m pytest tests/test_run_all.py`.
- Knowledge: from `task1-knowledge-brain`, run `python -m pytest tests`.
- Scope: from `task3-meeting-to-scope`, run `python -m pytest tests`.
- Inbox: `cd task2-inbox-agent && npm run build && npm test`

## Optional Claude comparison

The Inbox Agent has 50 labeled seed emails, so it supports a reproducible category-and-risk comparison between the local classifier and Claude Sonnet 5.5. The comparison sends those seed emails to Anthropic and writes `model_comparison_results.json` only after a complete successful run; an interrupted run leaves a `.partial` report with completed cases and reported usage. It enforces a conservative estimated maximum of USD 1; provider billing can vary. Set `ANTHROPIC_API_KEY` locally, then run `cd task2-inbox-agent && npm run compare-model`. Never paste the key into chat or commit it.

The Knowledge and Scope tasks do not yet have human-labeled gold answers for a meaningful model-accuracy comparison. Their local evaluations must not be presented as Claude model metrics.

Set `ANTHROPIC_API_KEY` to enable a real model adapter; the repository uses deterministic grounded/demo fallbacks without a key so it remains runnable.

## Submission status

Code, local test artifacts, and the refreshed face-introduction demo video are complete. The public sitemap crawl is complete; see [SITEMAP_CRAWL_REPORT.json](./SITEMAP_CRAWL_REPORT.json) for the one confirmed unreachable URL and retry results. This package uses local-only evaluations; real Anthropic/model metrics are not claimed. See [EVALS.md](./EVALS.md).
