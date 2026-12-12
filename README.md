# AI Tech Consultant

AI Tech Consultant is a three-task capstone project: a Python Knowledge Brain, a strict-TypeScript inbox agent, and a Python meeting-to-scope system.

## Run

1. Install: `python -m pip install -r requirements.txt pytest`
2. Install inbox dependencies: `cd task2-inbox-agent && npm install`
3. Start everything from the repository root: `python run_all.py`
4. Open Knowledge Brain at `http://127.0.0.1:8001`, Inbox at `http://127.0.0.1:3000`, and Scope at `http://127.0.0.1:8002`.

## Test

- Knowledge and Scope: `python -m pytest task1-knowledge-brain/tests task3-meeting-to-scope/tests`
- Inbox: `cd task2-inbox-agent && npm run build && npm test`

Set `ANTHROPIC_API_KEY` to enable a real model adapter; the repository uses deterministic grounded/demo fallbacks without a key so it remains runnable.

## Submission status

Code and local test artifacts are complete. Before submission, record the demo video and add live Anthropic/model metrics to [EVALS.md](./EVALS.md). Do not claim a real Claude or live crawling result unless those services were run.
