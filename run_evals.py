from __future__ import annotations

import csv
import importlib.util
import json
import os
import subprocess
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
    ("enable search filters", "search"),
    ("search category filter", "search"),
    ("mobile menu settings", "mobile"),
    ("payment gateway Stripe", "payment"),
    ("cancel subscription", "refund"),
    ("refund eligibility", "refund"),
    ("responsive header", "mobile"),
    ("PayPal checkout", "payment"),
    ("custom attribute filters", "search"),
    ("billing cancellation", "refund"),
    ("webhook setup", "payment"),
    ("theme color", "theme"),
    ("searchable fields", "search"),
    ("refund policy", "refund"),
    ("gateway credentials", "payment"),
    ("mobile breakpoint", "mobile"),
    ("location filter", "search"),
    ("cancel recurring charge", "refund"),
    ("transaction fees", "payment"),
    ("mobile layout", "mobile"),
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

    for index, (question, expected) in enumerate(knowledge_cases, start=1):
        started = time.perf_counter()
        evidence = knowledge_app.retriever(question, 5)
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        matched = any(
            expected in f"{item['title']} {item['url']} {item['text']}".lower()
            for item in evidence
        )
        rows.append({
            "task": "knowledge",
            "case_id": f"KB-{index:02d}",
            "model": "local_lexical",
            "passed": matched,
            "latency_ms": elapsed_ms,
            "cost": 0,
            "failure_reason": "" if matched else f"Expected topic not found: {expected}",
        })

    inbox_directory = ROOT / "task2-inbox-agent"
    npm = "npm.cmd" if os.name == "nt" else "npm"
    inbox_run = subprocess.run(
        [npm, "run", "--silent", "eval"],
        cwd=inbox_directory,
        capture_output=True,
        text=True,
        check=True,
    )
    inbox_results = json.loads(inbox_run.stdout)
    for result in inbox_results["cases"]:
        rows.append({
            "task": "inbox",
            "case_id": result["case_id"],
            "model": inbox_results["model"],
            "passed": result["passed"],
            "latency_ms": result["latency_ms"],
            "cost": 0,
            "failure_reason": "" if result["passed"] else f"Expected {result['expected']}; got {result['actual']}",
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
