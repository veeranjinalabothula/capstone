from app.main import retriever


def test_search_query_retrieves_search_article():
    evidence = retriever("How do I enable search filters?", 5)
    assert evidence
    assert any("search" in item["title"].lower() or "search" in item["text"].lower() for item in evidence)


def test_refund_query_retrieves_policy():
    evidence = retriever("Can I get a refund after cancellation?", 5)
    assert evidence
    assert any("refund" in item["title"].lower() or "refund" in item["text"].lower() for item in evidence)


def test_unknown_query_abstains():
    evidence = retriever("quantum submarine anchoring protocol", 5)
    assert evidence == []


def test_twenty_knowledge_eval_cases():
    cases = [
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
    for question, expected in cases:
        evidence = retriever(question, 5)
        assert evidence
        assert any(expected in item["text"].lower() or expected in item["title"].lower() for item in evidence)
