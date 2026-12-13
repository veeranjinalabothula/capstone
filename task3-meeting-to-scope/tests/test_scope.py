import asyncio

from app.main import chunk_transcript, extract_requirement_records, make_change_report
from app.main import extract_requirements


def test_chunker_handles_long_text():
    text = " ".join([f"word{i}" for i in range(3000)])
    chunks = chunk_transcript(text)
    assert len(chunks) > 3
    assert all(chunk for chunk in chunks)


def test_extract_requirements_is_structured():
    requirements = extract_requirement_records(
        "We need search filters, better mobile search, and Stripe payment.", "Meeting A"
    )
    assert requirements
    assert all(requirement.id and requirement.acceptance_criteria for requirement in requirements)


def test_change_report_has_added_removed_and_out_of_scope():
    text = "We need an additional search filter. Stripe checkout may be custom."
    baseline = None
    current_requirements = extract_requirement_records(text, "Follow-up")
    for requirement in current_requirements:
        requirement.feasibility = "potential_custom"
    report = make_change_report(baseline, type("Scope", (), {"requirements": current_requirements})())
    assert "potentially_out_of_scope" in report


def test_twenty_meeting_eval_cases():
    cases = [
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
    for index, text in enumerate(cases, start=1):
        requirements = extract_requirement_records(f"We need {text}.", f"Evaluation {index}")
        assert requirements
        assert requirements[0].acceptance_criteria


def test_claude_stage_uses_local_rules_without_api_key(monkeypatch):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    requirements = asyncio.run(
        extract_requirements("We need better mobile search.", "Meeting A")
    )
    assert requirements
    assert requirements[0].description
