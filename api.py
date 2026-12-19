"""
FastAPI backend for the AI Support Ticket Automation project.

Endpoints:
    GET  /                               -> Serves the 1-click web frontend
    GET  /api/health                     -> Checks workflow, Groq key, and SMTP status
    GET  /api/tickets                    -> Lists tickets processed in this session
    POST /api/tickets/solve              -> Runs workflow, sends email, returns result
    POST /api/tickets/{ticket_id}/resend -> Resends email for a solved ticket

Run from project root:
    uvicorn api:app --reload
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, EmailStr, Field

from src.email_service import send_ticket_solution_email
from src.llm import create_llm
from src.schemas import TicketResult
from src.workflow import CHAIN_LABELS, build_workflow, process_ticket

load_dotenv()

logger = logging.getLogger("support_ticket_api")
logging.basicConfig(level=logging.INFO)

PROJECT_ROOT = Path(__file__).resolve().parent
FRONTEND_FILE = PROJECT_ROOT / "frontend" / "index.html"

workflow_instance: Any = None
ticket_history: list[dict[str, Any]] = []


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Initialize the Groq LLM and LangChain workflow once on server startup."""
    global workflow_instance
    try:
        logger.info("Initializing Groq LLM and building support ticket workflow...")
        llm = create_llm()
        workflow_instance = build_workflow(llm)
        logger.info("Workflow ready.")
    except (Exception, SystemExit) as exc:
        logger.error("Failed to initialize workflow on startup: %s", exc)
        workflow_instance = None
    yield


app = FastAPI(
    title="AI Support Ticket Automation API",
    description="Real-time ticket triage, resolution, and 1-click automated email delivery.",
    version="1.0.0",
    lifespan=lifespan,
)

allowed_origins = [
    origin.strip()
    for origin in os.getenv("CORS_ORIGINS", "*").split(",")
    if origin.strip()
]
app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins,
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)


class TicketSubmitRequest(BaseModel):
    customer_name: str = Field(..., min_length=1, max_length=120)
    customer_email: EmailStr
    ticket: str = Field(..., min_length=5, max_length=5000)
    ticket_id: str | None = Field(default=None, max_length=40)
    send_email: bool = True


class EmailDeliveryStatus(BaseModel):
    sent: bool
    status: str  # "sent" | "skipped" | "failed"
    recipient: str
    message: str


class TicketSolveResponse(BaseModel):
    ticket_id: str
    customer_name: str
    customer_email: str
    ticket: str
    category: str
    routed_chain: str
    priority: str
    language: str
    case_analysis: dict[str, Any]
    resolution_type: str
    recommended_action: str
    requires_human: bool
    resolution_reason: str
    drafted_solution: str
    email: EmailDeliveryStatus
    processing_seconds: float
    processed_at: str


def _generate_ticket_id() -> str:
    return f"TKT-{uuid4().hex[:6].upper()}"


def _parse_case_summary(case_summary: str) -> dict[str, Any]:
    """Parse TicketResult.case_summary (JSON string) into a dict for the UI."""
    try:
        parsed = json.loads(case_summary)
        return parsed if isinstance(parsed, dict) else {"details": str(parsed)}
    except (json.JSONDecodeError, TypeError):
        return {"summary": str(case_summary)}


def _find_ticket(ticket_id: str) -> dict[str, Any] | None:
    for item in ticket_history:
        if item["ticket_id"] == ticket_id:
            return item
    return None


@app.get("/", include_in_schema=False)
def serve_frontend():
    if not FRONTEND_FILE.exists():
        return {"message": "API is running. frontend/index.html not found."}
    return FileResponse(FRONTEND_FILE)


@app.get("/api/health")
def health_check():
    return {
        "status": "ok",
        "workflow_ready": workflow_instance is not None,
        "groq_configured": bool(os.getenv("GROQ_API_KEY")),
        "smtp_configured": bool(os.getenv("SMTP_USER") and os.getenv("SMTP_PASSWORD")),
    }


@app.get("/api/tickets")
def list_processed_tickets():
    return {"tickets": ticket_history[:50]}


@app.post("/api/tickets/solve", response_model=TicketSolveResponse)
def solve_ticket(payload: TicketSubmitRequest):
    if workflow_instance is None:
        raise HTTPException(
            status_code=503,
            detail="Workflow is not initialized. Check GROQ_API_KEY in .env and restart the server.",
        )

    cleaned_id = (
        re.sub(r"[^A-Za-z0-9_-]", "", payload.ticket_id.strip())
        if payload.ticket_id and payload.ticket_id.strip()
        else _generate_ticket_id()
    )

    ticket_input = {
        "ticket_id": cleaned_id,
        "customer_name": payload.customer_name.strip(),
        "ticket": payload.ticket.strip(),
    }

    start = time.perf_counter()
    try:
        result: TicketResult = process_ticket(ticket_input, workflow_instance)
    except Exception as exc:
        logger.exception("Error while processing ticket %s: %s", cleaned_id, exc)
        raise HTTPException(
            status_code=500,
            detail=f"Workflow failed to process ticket: {exc}",
        )
    elapsed = round(time.perf_counter() - start, 2)

    case_analysis = _parse_case_summary(result.case_summary)
    routed_chain = CHAIN_LABELS.get(result.category, "General Chain")

    if payload.send_email:
        email_result = send_ticket_solution_email(
            to_email=str(payload.customer_email),
            customer_name=result.customer_name,
            ticket_id=result.ticket_id,
            category=result.category,
            priority=result.priority,
            resolution_type=result.resolution_type,
            recommended_action=result.recommended_action,
            requires_human=result.requires_human,
            drafted_solution=result.response,
        )
    else:
        email_result = {
            "sent": False,
            "status": "skipped",
            "recipient": str(payload.customer_email),
            "message": "Email sending was turned off for this ticket.",
        }

    response = TicketSolveResponse(
        ticket_id=result.ticket_id,
        customer_name=result.customer_name,
        customer_email=str(payload.customer_email),
        ticket=payload.ticket.strip(),
        category=result.category,
        routed_chain=routed_chain,
        priority=result.priority,
        language=result.language,
        case_analysis=case_analysis,
        resolution_type=result.resolution_type,
        recommended_action=result.recommended_action,
        requires_human=result.requires_human,
        resolution_reason=result.resolution_reason,
        drafted_solution=result.response,
        email=EmailDeliveryStatus(**email_result),
        processing_seconds=elapsed,
        processed_at=datetime.now(timezone.utc).isoformat(),
    )

    ticket_history.insert(0, response.model_dump())
    return response


@app.post("/api/tickets/{ticket_id}/resend", response_model=EmailDeliveryStatus)
def resend_ticket_email(ticket_id: str):
    """Resend the drafted solution email for a previously solved ticket."""
    record = _find_ticket(ticket_id)
    if record is None:
        raise HTTPException(status_code=404, detail=f"Ticket {ticket_id} not found in current session.")

    email_result = send_ticket_solution_email(
        to_email=record["customer_email"],
        customer_name=record["customer_name"],
        ticket_id=record["ticket_id"],
        category=record["category"],
        priority=record["priority"],
        resolution_type=record["resolution_type"],
        recommended_action=record["recommended_action"],
        requires_human=record["requires_human"],
        drafted_solution=record["drafted_solution"],
    )
    record["email"] = email_result
    return EmailDeliveryStatus(**email_result)
