from __future__ import annotations

import json
import logging
import os
import re
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

import httpx
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel, Field

ROOT = Path(__file__).resolve().parents[1]
DATA_DIR = ROOT / "data"
DATA_DIR.mkdir(parents=True, exist_ok=True)
DB_PATH = DATA_DIR / "scope.db"
KNOWLEDGE_URL = "http://127.0.0.1:8001"
LOGGER = logging.getLogger(__name__)


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat()


def db() -> sqlite3.Connection:
    connection = sqlite3.connect(DB_PATH)
    connection.row_factory = sqlite3.Row
    return connection


def init_db() -> None:
    with db() as connection:
        connection.executescript(
            """
            CREATE TABLE IF NOT EXISTS projects (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                baseline TEXT,
                current_version TEXT,
                approved_version TEXT,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS transcripts (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                title TEXT NOT NULL,
                meeting_date TEXT NOT NULL,
                kind TEXT NOT NULL,
                text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
            CREATE TABLE IF NOT EXISTS versions (
                id TEXT PRIMARY KEY,
                project_id TEXT NOT NULL,
                document TEXT NOT NULL,
                status TEXT NOT NULL,
                change_report TEXT NOT NULL,
                approved_by TEXT,
                approved_at TEXT,
                created_at TEXT NOT NULL
            );
            """
        )


init_db()


class TranscriptCreate(BaseModel):
    project_id: str | None = None
    project_name: str = Field(default="Website Improvement Project", max_length=200)
    title: str = Field(max_length=300)
    meeting_date: str = Field(max_length=50)
    kind: Literal["initial", "follow_up"] = "initial"
    text: str = Field(min_length=20, max_length=200_000)


class Requirement(BaseModel):
    id: str
    description: str
    source: str
    status: Literal["confirmed", "unclear", "disputed"] = "confirmed"
    priority: Literal["must_have", "should_have", "optional"] = "must_have"
    feasibility: Literal["existing_configuration", "existing_feature_limit", "potential_custom", "needs_clarification"]
    acceptance_criteria: str
    evidence: list[str] = Field(default_factory=list)


class TaskEstimate(BaseModel):
    name: str
    low_hours: float
    likely_hours: float
    high_hours: float
    assumptions: str


class ScopeDocument(BaseModel):
    objective: str
    problem: str
    requirements: list[Requirement]
    deliverables: list[str]
    exclusions: list[str]
    assumptions: list[str]
    client_responsibilities: list[str]
    open_questions: list[str]
    tasks: list[TaskEstimate]
    total_likely_hours: float
    proposal: str


class ApprovalRequest(BaseModel):
    approved_by: str = Field(min_length=2, max_length=200)


def chunk_transcript(text: str, chunk_size: int = 900, overlap: int = 180) -> list[str]:
    words = text.split()
    chunks: list[str] = []
    start = 0
    while start < len(words):
        chunks.append(" ".join(words[start:start + chunk_size]))
        start += chunk_size - overlap
    return chunks


def extract_requirement_records(text: str, title: str) -> list[Requirement]:
    patterns = [
        (r"(search[^.\n]{0,220})", "Improve website search", "Search behavior and filters", "Search returns the agreed fields and filters"),
        (r"(filter[^.\n]{0,220})", "Add search filters", "Filter controls", "Users can filter results by agreed attributes"),
        (r"(mobile[^.\n]{0,220})", "Improve mobile experience", "Mobile responsiveness", "Mobile navigation and search pass a recorded acceptance test"),
        (r"(payment|stripe|paypal|checkout[^.\n]{0,220})", "Configure or integrate payment workflow", "Payment setup", "Approved test payment completes successfully"),
        (r"(payment notification|order notification|email notification[^.\n]{0,220})", "Send payment and order notifications", "Notification workflow", "The configured recipient receives correct notification events"),
        (r"(new filter|additional filter[^.\n]{0,220})", "Add an additional search filter", "Additional filter requirement", "The new filter narrows results correctly"),
        (r"(deadline|delivery date|launch[^.\n]{0,220})", "Confirm delivery date", "Schedule", "Milestone dates are confirmed by the client"),
    ]
    found: list[Requirement] = []
    lower = text.lower()
    for pattern, description, source, acceptance in patterns:
        match = re.search(pattern, lower)
        if match:
            requirement_id = f"REQ-{len(found) + 1:03d}"
            source_excerpt = re.sub(r"\s+", " ", match.group(1)).strip()[:280]
            found.append(
                Requirement(
                    id=requirement_id,
                    description=description,
                    source=f"{title}: {source_excerpt}",
                    status="confirmed",
                    priority="must_have",
                    feasibility="needs_clarification",
                    acceptance_criteria=acceptance,
                    evidence=[source_excerpt],
                )
            )
    if not found:
        found.append(
            Requirement(
                id="REQ-001",
                description="Clarify the client's stated product and project requirements",
                source=title,
                status="unclear",
                priority="must_have",
                feasibility="needs_clarification",
                acceptance_criteria="The client confirms requirements and acceptance criteria",
                evidence=[text[:280]],
            )
        )
    return found


async def extract_requirements(text: str, title: str) -> list[Requirement]:
    api_key = os.getenv("ANTHROPIC_API_KEY")
    if not api_key:
        return extract_requirement_records(text, title)

    schema = {
        "type": "object",
        "properties": {
            "requirements": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "description": {"type": "string"},
                        "source_excerpt": {"type": "string"},
                        "status": {"type": "string", "enum": ["confirmed", "unclear", "disputed"]},
                        "priority": {"type": "string", "enum": ["must_have", "should_have", "optional"]},
                        "acceptance_criteria": {"type": "string"},
                    },
                    "required": [
                        "description",
                        "source_excerpt",
                        "status",
                        "priority",
                        "acceptance_criteria",
                    ],
                    "additionalProperties": False,
                },
            }
        },
        "required": ["requirements"],
        "additionalProperties": False,
    }
    prompt = (
        "Extract only requirements stated in this meeting transcript section. "
        "Do not turn assumptions into confirmed requirements. If a detail is vague, "
        "mark it unclear and write a question-like acceptance criterion. Preserve a "
        "short exact source excerpt for audit. Return an empty list if no requirement "
        "was discussed.\n\n"
        f"MEETING SECTION: {title}\n\nTRANSCRIPT:\n{text}"
    )
    try:
        async with httpx.AsyncClient(timeout=25.0) as client:
            response = await client.post(
                "https://api.anthropic.com/v1/messages",
                headers={
                    "x-api-key": api_key,
                    "anthropic-version": "2023-06-01",
                    "content-type": "application/json",
                },
                json={
                    "model": os.getenv(
                        "SCOPE_ANTHROPIC_MODEL",
                        os.getenv("ANTHROPIC_MODEL", "claude-sonnet-5-5"),
                    ),
                    "max_tokens": 1800,
                    "messages": [{"role": "user", "content": prompt}],
                    "tools": [
                        {
                            "name": "emit_requirements",
                            "description": "Return grounded, structured meeting requirements.",
                            "input_schema": schema,
                        }
                    ],
                    "tool_choice": {"type": "tool", "name": "emit_requirements"},
                },
            )
            response.raise_for_status()
            blocks = response.json().get("content", [])
            result = next(
                (
                    block.get("input")
                    for block in blocks
                    if block.get("type") == "tool_use"
                    and block.get("name") == "emit_requirements"
                ),
                None,
            )
            if not isinstance(result, dict):
                raise ValueError("Claude response did not contain structured requirements")
            requirements: list[Requirement] = []
            for index, item in enumerate(result.get("requirements", []), start=1):
                if not isinstance(item, dict):
                    raise ValueError("Claude returned a malformed requirement")
                excerpt = str(item["source_excerpt"]).strip()[:500]
                requirements.append(
                    Requirement(
                        id=f"REQ-{index:03d}",
                        description=str(item["description"]).strip(),
                        source=f"{title}: {excerpt}",
                        status=item["status"],
                        priority=item["priority"],
                        feasibility="needs_clarification",
                        acceptance_criteria=str(item["acceptance_criteria"]).strip(),
                        evidence=[excerpt] if excerpt else [],
                    )
                )
            return requirements
    except (httpx.HTTPError, ValueError, KeyError) as exc:
        LOGGER.warning("Claude requirement extraction failed; using local extraction: %s", exc)

    return extract_requirement_records(text, title)


async def check_knowledge(requirements: list[Requirement]) -> list[Requirement]:
    for requirement in requirements:
        query = requirement.description
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                response = await client.post(
                    f"{KNOWLEDGE_URL}/query",
                    json={"question": query, "limit": 3},
                )
                response.raise_for_status()
                result = response.json()
        except Exception:
            requirement.feasibility = "needs_clarification"
            requirement.evidence = ["Knowledge service unavailable"]
            continue

        answer = str(result.get("answer", "")).lower()
        sources = [str(source["url"]) for source in result.get("sources", [])]
        if result.get("status") != "answered" or result.get("needs_human"):
            requirement.feasibility = "needs_clarification"
            requirement.evidence = sources
        elif "custom" in answer or "custom development" in answer or "integration" in answer:
            requirement.feasibility = "potential_custom"
            requirement.evidence = sources
        elif "supports" in answer or "allows" in answer or "can be" in answer or "enable" in answer:
            requirement.feasibility = "existing_configuration"
            requirement.evidence = sources
        else:
            requirement.feasibility = "existing_feature_limit"
            requirement.evidence = sources
    return requirements


def estimate_requirements(requirements: list[Requirement]) -> tuple[list[TaskEstimate], float]:
    tasks: list[TaskEstimate] = []
    for requirement in requirements:
        feasibility = requirement.feasibility
        if feasibility == "existing_configuration":
            tasks.append(TaskEstimate(name=f"Configure: {requirement.description}", low_hours=1, likely_hours=2, high_hours=4, assumptions="Existing setting is available and client content is ready"))
        elif feasibility == "existing_feature_limit":
            tasks.append(TaskEstimate(name=f"Verify and configure: {requirement.description}", low_hours=2, likely_hours=4, high_hours=8, assumptions="Documented limitations do not require major development"))
        elif feasibility == "potential_custom":
            tasks.append(TaskEstimate(name=f"Custom implementation: {requirement.description}", low_hours=6, likely_hours=10, high_hours=18, assumptions="Scope, dependencies and test data are confirmed"))
        else:
            tasks.append(TaskEstimate(name=f"Investigate and clarify: {requirement.description}", low_hours=2, likely_hours=4, high_hours=8, assumptions="A human or specialist must confirm feasibility"))
    likely = round(sum(task.likely_hours for task in tasks), 1)
    return tasks, likely


def make_change_report(baseline: ScopeDocument | None, current: ScopeDocument) -> dict[str, list[str]]:
    baseline_requirements = {item.description: item for item in baseline.requirements} if baseline else {}
    current_requirements = {item.description: item for item in current.requirements}
    added = [item.description for key, item in current_requirements.items() if key not in baseline_requirements]
    removed = [item.description for key, item in baseline_requirements.items() if key not in current_requirements]
    modified: list[str] = []
    for key, previous in baseline_requirements.items():
        if key in current_requirements and previous.acceptance_criteria != current_requirements[key].acceptance_criteria:
            modified.append(key)
    out_of_scope = [
        item.description
        for item in current.requirements
        if item.feasibility == "potential_custom" or item.feasibility == "needs_clarification"
    ]
    return {"added": added, "removed": removed, "modified": modified, "potentially_out_of_scope": out_of_scope}


app = FastAPI(title="AI Tech Consultant - Meeting Scope", version="1.0.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])


@app.get("/health")
async def health() -> dict[str, str]:
    return {"status": "ok", "time": utcnow()}


@app.post("/projects")
async def create_project(payload: TranscriptCreate) -> dict[str, str]:
    project_id = payload.project_id or str(uuid.uuid4())
    with db() as connection:
        connection.execute(
            "INSERT OR IGNORE INTO projects (id,name,baseline,current_version,approved_version,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
            (project_id, payload.project_name, None, None, None, utcnow(), utcnow()),
        )
    return {"project_id": project_id}


@app.post("/meetings/analyze")
async def analyze_meeting(payload: TranscriptCreate) -> dict[str, object]:
    project_id = payload.project_id or str(uuid.uuid4())
    if payload.project_id is None:
        with db() as connection:
            connection.execute(
                "INSERT INTO projects (id,name,baseline,current_version,approved_version,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                (project_id, payload.project_name, None, None, None, utcnow(), utcnow()),
            )

    transcript_id = str(uuid.uuid4())
    with db() as connection:
        connection.execute(
            "INSERT INTO transcripts (id,project_id,title,meeting_date,kind,text,created_at) VALUES (?,?,?,?,?,?,?)",
            (transcript_id, project_id, payload.title, payload.meeting_date, payload.kind, payload.text, utcnow()),
        )

    chunks = chunk_transcript(payload.text)
    requirements: list[Requirement] = []
    for index, chunk in enumerate(chunks):
        requirements.extend(
            await extract_requirements(chunk, f"{payload.title} chunk {index + 1}")
        )
    unique: dict[str, Requirement] = {}
    for requirement in requirements:
        key = requirement.description
        unique[key] = requirement
    requirements = list(unique.values())
    for index, requirement in enumerate(requirements, start=1):
        requirement.id = f"REQ-{index:03d}"
    requirements = await check_knowledge(requirements)
    tasks, likely_hours = estimate_requirements(requirements)
    scope = ScopeDocument(
        objective=f"Deliver the agreed improvements for {payload.project_name}",
        problem="The client needs the stated website and payment requirements converted into testable deliverables.",
        requirements=requirements,
        deliverables=[requirement.description for requirement in requirements],
        exclusions=["Work not shown in the confirmed requirements", "Third-party licensing", "Unapproved custom integrations"],
        assumptions=["Client provides timely content and access", "Existing product access is available", "Estimates exclude major undisclosed dependencies"],
        client_responsibilities=["Confirm priorities", "Provide access and test data", "Complete acceptance review"],
        open_questions=[requirement.description for requirement in requirements if requirement.status == "unclear" or requirement.feasibility == "needs_clarification"],
        tasks=tasks,
        total_likely_hours=likely_hours,
        proposal=f"{payload.project_name}: a controlled implementation with {likely_hours:.1f} likely engineering hours.",
    )

    baseline: ScopeDocument | None = None
    with db() as connection:
        row = connection.execute(
            "SELECT approved_version FROM projects WHERE id=?", (project_id,)
        ).fetchone()
        if row and row["approved_version"]:
            baseline = ScopeDocument.model_validate_json(row["approved_version"])
    change_report = make_change_report(baseline, scope) if payload.kind == "follow_up" and baseline else {"added": [], "removed": [], "modified": [], "potentially_out_of_scope": []}
    version_id = str(uuid.uuid4())
    document_json = scope.model_dump_json()
    with db() as connection:
        connection.execute(
            "INSERT INTO versions (id,project_id,document,status,change_report,approved_by,approved_at,created_at) VALUES (?,?,?,?,?,?,?,?)",
            (version_id, project_id, document_json, "pending_approval", json.dumps(change_report), None, None, utcnow()),
        )
        connection.execute(
            "UPDATE projects SET current_version=?,updated_at=? WHERE id=?",
            (document_json, utcnow(), project_id),
        )
    return {
        "project_id": project_id,
        "transcript_id": transcript_id,
        "version_id": version_id,
        "status": "pending_approval",
        "scope": scope.model_dump(),
        "change_report": change_report,
    }


@app.post("/projects/{project_id}/versions/{version_id}/approve")
async def approve_version(project_id: str, version_id: str, payload: ApprovalRequest) -> dict[str, str]:
    with db() as connection:
        row = connection.execute(
            "SELECT document FROM versions WHERE id=? AND project_id=?", (version_id, project_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Version not found")
        connection.execute(
            "UPDATE versions SET status='approved',approved_by=?,approved_at=? WHERE id=?",
            (payload.approved_by, utcnow(), version_id),
        )
        connection.execute(
            "UPDATE projects SET approved_version=?,current_version=?,updated_at=? WHERE id=?",
            (row["document"], row["document"], utcnow(), project_id),
        )
    return {"status": "approved", "approved_by": payload.approved_by}


@app.post("/projects/{project_id}/versions/{version_id}/reject")
async def reject_version(project_id: str, version_id: str) -> dict[str, str]:
    with db() as connection:
        row = connection.execute(
            "SELECT id FROM versions WHERE id=? AND project_id=?", (version_id, project_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Version not found")
        connection.execute(
            "UPDATE versions SET status='rejected' WHERE id=?",
            (version_id,),
        )
    return {"status": "rejected"}


@app.post("/projects/{project_id}/versions/{version_id}/send")
async def send_version(project_id: str, version_id: str) -> dict[str, str]:
    with db() as connection:
        row = connection.execute(
            "SELECT status FROM versions WHERE id=? AND project_id=?", (version_id, project_id)
        ).fetchone()
        if not row:
            raise HTTPException(status_code=404, detail="Version not found")
        if row["status"] != "approved":
            raise HTTPException(
                status_code=409,
                detail="Proposal cannot be sent until this version is approved.",
            )
    return {"status": "sent", "mode": "simulated_delivery"}


@app.get("/projects/{project_id}/versions")
def versions(project_id: str) -> list[dict[str, object]]:
    with db() as connection:
        rows = connection.execute(
            "SELECT id,status,change_report,approved_by,approved_at,created_at FROM versions WHERE project_id=? ORDER BY created_at",
            (project_id,),
        ).fetchall()
    return [dict(row) for row in rows]


@app.get("/", response_class=HTMLResponse)
def scope_ui() -> str:
    return """<!doctype html><html><head><meta charset="utf-8"><title>Scope Builder</title><style>body{font-family:system-ui;margin:0;background:#f5f7fb}.wrap{max-width:1000px;margin:auto;padding:24px}.card{background:white;border-radius:14px;padding:18px}textarea{width:100%;height:250px;border:1px solid #ccd4e3;border-radius:8px;padding:12px}button{border:0;border-radius:8px;background:#5b5ce2;color:white;padding:10px 14px;margin-top:8px}.grid{display:grid;grid-template-columns:1fr 1fr;gap:16px}pre{white-space:pre-wrap}</style></head><body><div class="wrap"><h1>Meeting to Scope</h1><div class="grid"><div class="card"><textarea id="transcript" placeholder="Paste a meeting transcript"></textarea><button onclick="analyze()">Generate scope</button></div><div class="card"><h3>Output</h3><pre id="output"></pre></div></div></div><script>async function analyze(){const text=document.getElementById('transcript').value;const r=await fetch('/meetings/analyze',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({title:'Client meeting',meeting_date:new Date().toISOString().slice(0,10),kind:'initial',text})});const d=await r.json();document.getElementById('output').textContent=JSON.stringify(d,null,2)}</script></body></html>"""
