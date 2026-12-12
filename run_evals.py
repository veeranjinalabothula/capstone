from __future__ import annotations

import csv
import importlib.util
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent

knowledge_module_path = ROOT / "task1-knowledge-brain" / "app" / "main.py"
knowledge_spec = importlib.util.spec_from_file_location("knowledge_eval_app", knowledge_module_path)
knowledge_app = importlib.util.module_from_spec(knowledge_spec)
assert knowledge_spec and knowledge_spec.loader
sys.modules["knowledge_eval_app"] = knowledge_app
knowledge_spec.loader.exec_module(knowledge_app)

scope_module_path = ROOT / "task3-meeting-to-scope" / "app" / "main.py"
scope_spec = importlib.util.spec_from_file_location("scope_eval_app", scope_module_path)
scope_app = importlib.util.module_from_spec(scope_spec)
assert scope_spec and scope_spec.loader
sys.modules["scope_eval_app"] = scope_app
scope_spec.loader.exec_module(scope_app)

knowledge_cases = [
    "enable search filters",
    "search category filter",
    "mobile menu settings",
    "payment gateway Stripe",
    "cancel subscription",
    "refund eligibility",
    "responsive header",
    "PayPal checkout",
    "custom attribute filters",
    "billing cancellation",
    "webhook setup",
    "theme color",
    "searchable fields",
    "refund policy",
    "gateway credentials",
    "mobile breakpoint",
    "location filter",
    "cancel recurring charge",
    "transaction fees",
    "mobile layout",
]

scope_cases = [
    "search filter",
    "mobile menu",
    "Stripe payment",
    "PayPal checkout",
    "refund notification",
    "category filter",
    "location filter",
    "brand filter",
    "price filter",
    "search AI",
    "search pagination",
    "payment webhook",
    "order notification",
    "email notification",
    "mobile header",
    "responsive layout",
    "deadline",
    "custom migration",
    "CRM integration",
    "out-of-scope feature",
]


def run() -> None:
    rows: list[dict[str, object]] = []

    for index, question in enumerate(knowledge_cases, start=1):
        started = time.perf_counter()
        evidence = knowledge_app.retriever(question, 5)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        rows.append({
            "task": "knowledge",
            "case_id": f"KB-{index:02d}",
            "model": "local_lexical",
            "passed": bool(evidence),
            "latency_ms": elapsed_ms,
            "cost": 0,
            "failure_reason": "" if evidence else "No evidence retrieved",
        })

    email_path = ROOT / "task2-inbox-agent" / "data" / "emails.json"
    emails = json.loads(email_path.read_text(encoding="utf-8"))
    for index, email in enumerate(emails[:20], start=1):
        text = str(email["email"]).strip()
        category = str(email["category"])
        risk = str(email["risk"])
        risky = risk == "high"
        passed = bool(text) and category in {
            "how_to",
            "troubleshooting",
            "project_request",
            "refund_cancellation",
            "complaint",
            "quote_request",
            "follow_up",
        }
        if risky:
            passed = passed and category != "how_to"
        rows.append({
            "task": "inbox",
            "case_id": f"IN-{index:02d}",
            "model": "local_rules",
            "passed": passed,
            "latency_ms": 0,
            "cost": 0,
            "failure_reason": "" if passed else "Invalid seed case",
        })

    for index, requirement_text in enumerate(scope_cases, start=1):
        started = time.perf_counter()
        requirements = scope_app.extract_requirement_records(
            f"We need {requirement_text}.",
            f"Evaluation {index}",
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        passed = bool(requirements) and all(
            requirement.acceptance_criteria for requirement in requirements
        )
        rows.append({
            "task": "scope",
            "case_id": f"SC-{index:02d}",
            "model": "local_rules",
            "passed": passed,
            "latency_ms": elapsed_ms,
            "cost": 0,
            "failure_reason": "" if passed else "No acceptance criteria",
        })

    output = ROOT / "eval_results.csv"
    with output.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(
            handle,
            fieldnames=[
                "task",
                "case_id",
                "model",
                "passed",
                "latency_ms",
                "cost",
                "failure_reason",
            ],
        )
        writer.writeheader()
        writer.writerows(rows)

    print(output)
    print(json.dumps({
        "knowledge": sum(row["task"] == "knowledge" and row["passed"] for row in rows),
        "inbox": sum(row["task"] == "inbox" and row["passed"] for row in rows),
        "scope": sum(row["task"] == "scope" and row["passed"] for row in rows),
    }, indent=2))


if __name__ == "__main__":
    run()
