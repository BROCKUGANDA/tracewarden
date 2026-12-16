"""Warden Intelligence Assistant endpoint (read-only, audited)."""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy.orm import Session

from tracewarden_api.assistant.service import run_query
from tracewarden_api.config import get_settings
from tracewarden_api.deps import Principal, get_db, require_scope
from tracewarden_api.routers._helpers import audit

router = APIRouter(prefix="/assistant", tags=["assistant"])


class AssistantContext(BaseModel):
    model_config = ConfigDict(extra="ignore")

    trace_record_id: str | None = None
    trace_id: str | None = None
    finding_id: str | None = None
    policy_id: str | None = None
    severity: str | None = None


class AssistantQueryRequest(BaseModel):
    question: str = Field(min_length=1, max_length=2000)
    context: AssistantContext = Field(default_factory=AssistantContext)


class CitationOut(BaseModel):
    kind: str
    id: str
    label: str


class ToolCallOut(BaseModel):
    tool: str
    args_summary: dict[str, Any]
    result_count: int


class AssistantQueryOut(BaseModel):
    answer: str
    citations: list[CitationOut]
    confidence_state: str
    tool_calls: list[ToolCallOut]
    model: str


@router.post("/query", response_model=AssistantQueryOut)
def query_assistant(
    body: AssistantQueryRequest,
    request: Request,
    principal: Principal = Depends(require_scope()),
    session: Session = Depends(get_db),
) -> AssistantQueryOut:
    result = run_query(
        session,
        principal.tenant_id,
        question=body.question,
        context=body.context.model_dump(),
        settings=get_settings(),
    )
    audit(
        session,
        request,
        principal,
        action="assistant.query",
        resource_type="assistant",
        resource_id=None,
        detail={
            "tools": [c["tool"] for c in result["tool_calls"]],
            "citations": [c["id"] for c in result["citations"]],
            "confidence_state": result["confidence_state"],
            "model": result["model"],
        },
    )
    session.commit()
    return AssistantQueryOut.model_validate(result)
