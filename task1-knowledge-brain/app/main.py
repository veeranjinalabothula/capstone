from __future__ import annotations

import hashlib
import html
import json
import re
import sqlite3
import threading
import time
import uuid
import os
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree

import httpx
from bs4 import BeautifulSoup
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "knowledge.db"
SITEMAP_URL = "https://support.brilliantdirectories.com/support/sitemap.xml"


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def connect() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with connect() as db:
        db.executescript(
            """
            CREATE TABLE IF NOT EXISTS articles (
                url TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                content TEXT NOT NULL,
                image_refs TEXT NOT NULL,
                content_hash TEXT NOT NULL,
                last_modified TEXT,
                active INTEGER NOT NULL DEFAULT 1,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS chunks (
                id TEXT PRIMARY KEY,
                url TEXT NOT NULL,
                title TEXT NOT NULL,
                text TEXT NOT NULL,
                image_refs TEXT NOT NULL,
                active INTEGER NOT NULL DEFAULT 1
            );
            CREATE TABLE IF NOT EXISTS ingestion_jobs (
                id TEXT PRIMARY KEY,
                state TEXT NOT NULL,
                report TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT
            );
            CREATE TABLE IF NOT EXISTS escalations (
                id TEXT PRIMARY KEY,
                question TEXT NOT NULL,
                evidence TEXT NOT NULL,
                reason TEXT NOT NULL,
                status TEXT NOT NULL,
                answer TEXT,
                resolved_at TEXT,
                created_at TEXT NOT NULL
            );
            """
        )


init_db()


SEED_ARTICLES: list[dict[str, Any]] = [
    {
        "url": "https://support.brilliantdirectories.com/support/solutions/articles/search",
        "title": "Configure website search and filters",
        "content": "Search settings allow an administrator to enable search filters, choose searchable fields, and configure result sorting. Open Settings, then Website, then Search. Existing product search supports category, location, and custom attribute filters when those fields are enabled. Advanced semantic AI search requires a custom integration.",
        "images": [{"url": "/images/search-settings.png", "description": "Screenshot showing the Search section with searchable fields and filter controls"}],
    },
    {
        "url": "https://support.brilliantdirectories.com/support/solutions/articles/refunds",
        "title": "Cancellations and refunds",
        "content": "Customers can cancel a subscription from Account Billing. Refund eligibility depends on the payment processor and account terms. Support should not promise a refund automatically; collect the invoice and cancel the recurring charge before escalation to billing.",
        "images": [{"url": "/images/billing-cancel.png", "description": "Screenshot of the account Billing page and cancellation control"}],
    },
    {
        "url": "https://support.brilliantdirectories.com/support/solutions/articles/payments",
        "title": "Payment gateway setup",
        "content": "The platform supports Stripe and PayPal gateways through the Payments settings. External gateway credentials and webhook setup are required. Transaction fees and provider availability vary by account.",
        "images": [{"url": "/images/payment-gateway.png", "description": "Screenshot of gateway configuration fields"}],
    },
    {
        "url": "https://support.brilliantdirectories.com/support/solutions/articles/mobile",
        "title": "Mobile website appearance",
        "content": "A responsive theme can be adjusted in Design settings. Administrators can edit the mobile header, menu, colors, typography, and breakpoint behavior. Custom mobile layouts may require theme development.",
        "images": [{"url": "/images/mobile-design.png", "description": "Screenshot of responsive design controls"}],
    },
]


def seed_if_empty() -> None:
    with connect() as db:
        if db.execute("SELECT COUNT(*) AS count FROM articles").fetchone()["count"] == 0:
            for article in SEED_ARTICLES:
                save_article(article)


def save_article(article: dict[str, Any]) -> None:
    text = article["content"]
    content_hash = hashlib.sha256(text.encode()).hexdigest()
    with connect() as db:
        db.execute(
            """
            INSERT OR REPLACE INTO articles
            (url,title,content,image_refs,content_hash,last_modified,active,updated_at)
            VALUES (?,?,?,?,?,?,1,?)
            """,
            (
                article["url"],
                article["title"],
                text,
                json.dumps(article.get("images", [])),
                content_hash,
                utcnow(),
                utcnow(),
            ),
        )
        db.execute("DELETE FROM chunks WHERE url=?", (article["url"],))
        words = re.findall(r"[^.!?]+[.!?]?", text)
        for index, chunk_text in enumerate(words):
            chunk_text = chunk_text.strip()
            if chunk_text:
                db.execute(
                    "INSERT INTO chunks (id,url,title,text,image_refs,active) VALUES (?,?,?,?,?,1)",
                    (
                        hashlib.sha1(f"{article['url']}:{index}".encode()).hexdigest(),
                        article["url"],
                        article["title"],
                        chunk_text,
                        json.dumps(article.get("images", [])),
                    ),
                )


seed_if_empty()


class QueryRequest(BaseModel):
    question: str = Field(min_length=3, max_length=4000)
    context: str | None = Field(default=None, max_length=8000)
    limit: int = Field(default=5, ge=1, le=20)


class Source(BaseModel):
    title: str
    url: str
    relevance: float
    excerpt: str


class ImageReference(BaseModel):
    url: str
    description: str


class QueryResponse(BaseModel):
    answer: str
    status: str
    sources: list[Source]
    images: list[ImageReference]
    confidence: float
    needs_human: bool
    escalation_id: str | None = None


class EscalationCreate(BaseModel):
    question: str = Field(min_length=3, max_length=4000)
    evidence: list[str] = Field(default_factory=list)
    reason: str = Field(default="Insufficient evidence", max_length=1000)


class EscalationResolve(BaseModel):
    answer: str = Field(min_length=3, max_length=12000)


app = FastAPI(title="AI Tech Consultant - Knowledge Brain", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


def tokenize(text: str) -> set[str]:
    stop_words = {
        "a", "an", "and", "are", "as", "at", "be", "can", "do", "does", "for",
        "from", "how", "i", "in", "is", "it", "me", "of", "on", "or", "the",
        "policy", "to", "what", "when", "where", "which", "who", "why", "with",
        "you", "your",
    }
    tokens = set()
    for token in re.findall(r"[a-z0-9]+", text.lower()):
        if token in stop_words or len(token) <= 1:
            continue
        if token in {"cancellation", "cancellations"}:
            token = "cancel"
        elif token.endswith("ies") and len(token) > 4:
            token = token[:-3] + "y"
        elif token.endswith("s") and len(token) > 4 and not token.endswith("ss"):
            token = token[:-1]
        tokens.add(token)
    return tokens


def retriever(question: str, limit: int) -> list[dict[str, Any]]:
    query_tokens = tokenize(question)
    if not query_tokens:
        return []
    with connect() as db:
        articles = db.execute(
            "SELECT url,title,content,image_refs FROM articles WHERE active=1"
        ).fetchall()
        chunks = db.execute(
            "SELECT url,title,text FROM chunks WHERE active=1"
        ).fetchall()
    chunks_by_url: dict[str, list[Any]] = {}
    for chunk in chunks:
        chunks_by_url.setdefault(chunk["url"], []).append(chunk)
    document_frequency: dict[str, int] = {token: 0 for token in query_tokens}
    article_tokens: dict[str, tuple[set[str], set[str]]] = {}
    for article in articles:
        title_tokens = tokenize(article["title"])
        content_tokens = tokenize(article["content"])
        article_tokens[article["url"]] = (title_tokens, content_tokens)
        row_tokens = title_tokens | content_tokens
        for token in query_tokens & row_tokens:
            document_frequency[token] += 1
    known_tokens = {
        token for token in query_tokens if document_frequency[token] > 0
    }
    if not known_tokens:
        return []
    token_weights = {
        token: 1.0 + (len(articles) / (1 + document_frequency[token])) ** 0.5
        for token in known_tokens
    }
    total_weight = sum(token_weights.values())
    minimum_matches = 1 if len(query_tokens) == 1 else 2
    matches: list[dict[str, Any]] = []
    for article in articles:
        title_tokens, content_tokens = article_tokens[article["url"]]
        matched = known_tokens & (content_tokens | title_tokens)
        if len(matched) < minimum_matches:
            continue
        weighted_match = sum(
            token_weights[token] * (1.5 if token in title_tokens else 1.0)
            for token in matched
        )
        title_bonus = 0.1 if known_tokens & title_tokens else 0
        relevance = min(0.99, weighted_match / (total_weight * 1.5) + title_bonus)
        if relevance >= 0.55:
            ranked_chunks = []
            for chunk in chunks_by_url.get(article["url"], []):
                chunk_tokens = tokenize(chunk["text"])
                chunk_match = known_tokens & chunk_tokens
                if chunk_match:
                    chunk_score = sum(token_weights[token] for token in chunk_match)
                    ranked_chunks.append((chunk_score, chunk["text"]))
            ranked_chunks.sort(key=lambda item: item[0], reverse=True)
            evidence_text = " ".join(text for _, text in ranked_chunks[:3])
            matches.append(
                {
                    "title": article["title"],
                    "url": article["url"],
                    "text": evidence_text or article["content"][:2400],
                    "images": json.loads(article["image_refs"]),
                    "relevance": round(relevance, 3),
                }
            )
    matches.sort(key=lambda item: item["relevance"], reverse=True)
    deduplicated: dict[str, dict[str, Any]] = {}
    for match in matches:
        if match["url"] not in deduplicated:
            deduplicated[match["url"]] = match
    return list(deduplicated.values())[:limit]


async def answer_with_claude(question: str, evidence: list[dict[str, Any]]) -> str | None:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return None
    evidence_text = "\n\n".join(
        f"Source: {item['title']} ({item['url']})\n{item['text']}"
        for item in evidence
    )
    prompt = (
        "Answer only from the evidence below. Do not invent facts. "
        "If evidence is insufficient, say that it is insufficient.\n\n"
        f"EVIDENCE:\n{evidence_text}\n\nQUESTION:\n{question}"
    )
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
                    "max_tokens": 700,
                    "messages": [{"role": "user", "content": prompt}],
                },
            )
            response.raise_for_status()
            content = response.json().get("content", [])
            text = "".join(
                block.get("text", "")
                for block in content
                if block.get("type") == "text"
            ).strip()
            return text or None
    except Exception:
        return None


@app.get("/health")
def health() -> dict[str, Any]:
    with connect() as db:
        article_count = db.execute("SELECT COUNT(*) AS count FROM articles WHERE active=1").fetchone()["count"]
        escalation_count = db.execute("SELECT COUNT(*) AS count FROM escalations WHERE status='open'").fetchone()["count"]
    return {"status": "ok", "articles": article_count, "open_escalations": escalation_count, "time": utcnow()}


@app.post("/query", response_model=QueryResponse)
async def query(request: QueryRequest) -> QueryResponse:
    evidence = retriever(request.question, request.limit)
    if not evidence:
        escalation_id = str(uuid.uuid4())
        with connect() as db:
            db.execute(
                "INSERT INTO escalations (id,question,evidence,reason,status,answer,resolved_at,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (escalation_id, request.question, "[]", "No relevant indexed evidence", "open", None, None, utcnow()),
            )
        return QueryResponse(
            answer="I do not have enough evidence in the knowledge base to answer this reliably.",
            status="insufficient_evidence",
            sources=[],
            images=[],
            confidence=0.0,
            needs_human=True,
            escalation_id=escalation_id,
        )

    best = evidence[0]
    with connect() as db:
        full_article = db.execute(
            "SELECT content FROM articles WHERE url=? AND active=1", (best["url"],)
        ).fetchone()
    answer_text = full_article["content"] if full_article else best["text"]
    claude_answer = await answer_with_claude(request.question, evidence)
    if claude_answer:
        answer_text = claude_answer
    sources = [
        Source(title=item["title"], url=item["url"], relevance=item["relevance"], excerpt=item["text"])
        for item in evidence
    ]
    image_refs: list[ImageReference] = []
    seen_images: set[str] = set()
    for item in evidence:
        for image in item["images"]:
            image_url = str(image.get("url", ""))
            if image_url not in seen_images:
                seen_images.add(image_url)
                image_refs.append(ImageReference(url=image_url, description=str(image.get("description", "Article screenshot"))))

    top_relevance = max(item["relevance"] for item in evidence)
    needs_human = top_relevance < 0.58
    if needs_human:
        escalation_id = str(uuid.uuid4())
        with connect() as db:
            db.execute(
                "INSERT INTO escalations (id,question,evidence,reason,status,answer,resolved_at,created_at) VALUES (?,?,?,?,?,?,?,?)",
                (
                    escalation_id,
                    request.question,
                    json.dumps([item["url"] for item in evidence]),
                    "Low retrieval confidence",
                    "open",
                    None,
                    None,
                    utcnow(),
                ),
            )
    else:
        escalation_id = None

    return QueryResponse(
        answer=answer_text,
        status="answered" if not needs_human else "insufficient_evidence",
        sources=sources,
        images=image_refs,
        confidence=round(top_relevance, 3),
        needs_human=needs_human,
        escalation_id=escalation_id,
    )


@app.post("/escalations")
def create_escalation(payload: EscalationCreate) -> dict[str, Any]:
    escalation_id = str(uuid.uuid4())
    with connect() as db:
        db.execute(
            "INSERT INTO escalations (id,question,evidence,reason,status,answer,resolved_at,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (escalation_id, payload.question, json.dumps(payload.evidence), payload.reason, "open", None, None, utcnow()),
        )
    return {"id": escalation_id, "status": "open", "created_at": utcnow()}


@app.post("/escalations/{escalation_id}/resolve")
def resolve_escalation(escalation_id: str, payload: EscalationResolve) -> dict[str, Any]:
    with connect() as db:
        row = db.execute("SELECT id FROM escalations WHERE id=?", (escalation_id,)).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Escalation not found")
        db.execute(
            "UPDATE escalations SET status='resolved',answer=?,resolved_at=? WHERE id=?",
            (payload.answer, utcnow(), escalation_id),
        )
    save_article({
        "url": f"expert://answer/{escalation_id}",
        "title": f"Expert answer {escalation_id}",
        "content": payload.answer,
        "images": [],
    })
    return {"id": escalation_id, "status": "resolved"}


ingestion_lock = threading.Lock()
ingestion_state: dict[str, Any] = {"id": None, "state": "idle", "report": {}}


def parse_sitemap(xml_text: str) -> list[tuple[str, str | None]]:
    root = ElementTree.fromstring(xml_text)
    namespace = {"sm": "http://www.sitemaps.org/schemas/sitemap/0.9"}
    pages: list[tuple[str, str | None]] = []
    for url_node in root.findall(".//sm:url", namespace):
        loc = url_node.find("sm:loc", namespace)
        modified = url_node.find("sm:lastmod", namespace)
        if loc is not None and loc.text:
            pages.append((loc.text.strip(), modified.text.strip() if modified is not None and modified.text else None))
    return pages


@app.post("/ingestion/run")
def run_ingestion() -> dict[str, Any]:
    if not ingestion_lock.acquire(blocking=False):
        return {"status": "already_running", "job": ingestion_state}
    job_id = str(uuid.uuid4())
    ingestion_state.update({"id": job_id, "state": "running", "report": {"added": 0, "updated": 0, "removed": 0, "failed": 0}})
    with connect() as db:
        db.execute(
            "INSERT INTO ingestion_jobs (id,state,report,started_at,finished_at) VALUES (?,?,?,?,?)",
            (job_id, "running", json.dumps(ingestion_state["report"]), utcnow(), None),
        )

    def worker() -> None:
        report = {"added": 0, "updated": 0, "removed": 0, "failed": 0}
        try:
            response = httpx.get(SITEMAP_URL, timeout=20.0)
            response.raise_for_status()
            pages = parse_sitemap(response.text)
            if not pages:
                raise RuntimeError("Sitemap contained no URLs")
            with connect() as db:
                existing_urls = {row["url"] for row in db.execute("SELECT url FROM articles").fetchall()}
            new_urls = {url for url, _ in pages}
            seed_urls = {article["url"] for article in SEED_ARTICLES}
            removed = existing_urls - new_urls - seed_urls
            for url in removed:
                if url.startswith("https://support"):
                    with connect() as db:
                        db.execute("UPDATE articles SET active=0 WHERE url=?", (url,))
                        db.execute("UPDATE chunks SET active=0 WHERE url=?", (url,))
                    report["removed"] += 1
            for url, modified in pages:
                try:
                    page = httpx.get(url, timeout=15.0, follow_redirects=True)
                    page.raise_for_status()
                    soup = BeautifulSoup(page.text, "html.parser")
                    title_node = soup.find("h1") or soup.title
                    title = title_node.get_text(" ", strip=True) if title_node else url.rsplit("/", 1)[-1]
                    main = soup.find("article") or soup.find("main") or soup
                    content = " ".join(main.stripped_strings)
                    content = re.sub(r"\s+", " ", content)[:12000]
                    if not content:
                        continue
                    images = []
                    for image in main.find_all("img")[:10]:
                        src = image.get("src") or ""
                        alt = image.get("alt") or "Article screenshot"
                        if src:
                            images.append({"url": src if src.startswith("http") else f"https://support.brilliantdirectories.com{src}", "description": alt})
                    article = {"url": url, "title": title, "content": content, "images": images}
                    is_new = url not in existing_urls
                    save_article(article)
                    report["added" if is_new else "updated"] += 1
                    time.sleep(0.15)
                except Exception:
                    report["failed"] += 1
        except Exception as exc:
            report["failed"] += 1
            report["error"] = str(exc)
        finally:
            ingestion_state.update({"state": "completed", "report": report})
            with connect() as db:
                db.execute(
                    "UPDATE ingestion_jobs SET state='completed',report=?,finished_at=? WHERE id=?",
                    (json.dumps(report), utcnow(), job_id),
                )
            ingestion_lock.release()

    threading.Thread(target=worker, daemon=True).start()
    return {"status": "running", "job_id": job_id}


@app.get("/ingestion/status")
def ingestion_status() -> dict[str, Any]:
    with connect() as db:
        latest = db.execute("SELECT * FROM ingestion_jobs ORDER BY started_at DESC LIMIT 1").fetchone()
    if latest:
        result = dict(latest)
        result["report"] = json.loads(result["report"])
        return result
    return ingestion_state


@app.get("/escalations")
def list_escalations() -> list[dict[str, Any]]:
    with connect() as db:
        rows = db.execute("SELECT * FROM escalations ORDER BY created_at DESC").fetchall()
    return [dict(row) for row in rows]


@app.get("/", response_class=HTMLResponse)
def chat_ui() -> str:
    return """
<!doctype html><html><head><meta charset="utf-8"><title>Knowledge Brain</title>
<style>body{font-family:system-ui;margin:0;background:#f5f7fb;color:#172033}.shell{max-width:900px;margin:auto;padding:24px}h1{margin:0 0 16px}.chat{background:white;border-radius:16px;padding:20px;box-shadow:0 8px 30px #dfe4ef}textarea{width:100%;height:100px;padding:12px;border:1px solid #ccd4e3;border-radius:10px}button{background:#5b5ce2;color:white;border:0;border-radius:8px;padding:10px 16px;margin-top:8px}.answer{margin-top:18px}.source{margin:6px 0}</style></head>
<body><div class="shell"><h1>Knowledge Brain</h1><div class="chat"><textarea id="q" placeholder="Ask a product question"></textarea><br><button onclick="ask()">Ask</button><div id="a" class="answer"></div></div></div>
<script>async function ask(){const q=document.queryElementById('q').value;const r=await fetch('/query',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q})});const d=await r.json();document.getElementById('a').innerHTML='<b>'+d.status+'</b><p>'+d.answer+'</p>'+d.sources.map(s=>'<div class=\"source\"><a href=\"'+s.url+'\" target=\"_blank\">'+s.title+'</a> ('+s.relevance+')</div>').join('')}</script></body></html>
"""
