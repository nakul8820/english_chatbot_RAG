"""
REST API: assistant profiles (persona, company context, optional RAG) and document ingest.
"""

from __future__ import annotations

import logging
from typing import Optional
from uuid import UUID

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AssistantProfile, Conversation
from db.session import async_session_maker
from services.rag_service import index_text_document

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Assistants"])


async def get_db():
    async with async_session_maker() as session:
        yield session


class AssistantCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=255)
    persona_text: str = ""
    company_context_text: str = ""
    rag_enabled: bool = False
    llm_temperature: float = Field(0.7, ge=0.0, le=2.0)


class AssistantOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    name: str
    persona_text: str
    company_context_text: str
    rag_enabled: bool
    llm_temperature: float


@router.post("/assistants", response_model=AssistantOut)
async def create_assistant(body: AssistantCreate, session: AsyncSession = Depends(get_db)):
    p = AssistantProfile(
        name=body.name,
        persona_text=body.persona_text,
        company_context_text=body.company_context_text,
        rag_enabled=body.rag_enabled,
        llm_temperature=body.llm_temperature,
    )
    session.add(p)
    await session.commit()
    await session.refresh(p)
    return AssistantOut(
        id=str(p.id),
        name=p.name,
        persona_text=p.persona_text,
        company_context_text=p.company_context_text,
        rag_enabled=p.rag_enabled,
        llm_temperature=p.llm_temperature,
    )


@router.get("/assistants", response_model=list[AssistantOut])
async def list_assistants(session: AsyncSession = Depends(get_db)):
    r = await session.execute(select(AssistantProfile).order_by(AssistantProfile.created_at.desc()))
    rows = r.scalars().all()
    return [
        AssistantOut(
            id=str(p.id),
            name=p.name,
            persona_text=p.persona_text,
            company_context_text=p.company_context_text,
            rag_enabled=p.rag_enabled,
            llm_temperature=p.llm_temperature,
        )
        for p in rows
    ]


@router.get("/assistants/{assistant_id}", response_model=AssistantOut)
async def get_assistant(assistant_id: UUID, session: AsyncSession = Depends(get_db)):
    p = await session.get(AssistantProfile, assistant_id)
    if not p:
        raise HTTPException(404, "Assistant not found")
    return AssistantOut(
        id=str(p.id),
        name=p.name,
        persona_text=p.persona_text,
        company_context_text=p.company_context_text,
        rag_enabled=p.rag_enabled,
        llm_temperature=p.llm_temperature,
    )


class ConversationCreate(BaseModel):
    assistant_profile_id: Optional[str] = None
    title: str = "Chat"


@router.post("/conversations")
async def create_conversation(body: ConversationCreate, session: AsyncSession = Depends(get_db)):
    pid = None
    if body.assistant_profile_id:
        try:
            pid = UUID(body.assistant_profile_id)
        except ValueError as e:
            raise HTTPException(400, "Invalid assistant_profile_id") from e

    c = Conversation(assistant_profile_id=pid, title=body.title or "Chat")
    session.add(c)
    await session.commit()
    await session.refresh(c)
    return {"conversation_id": str(c.id), "title": c.title}


@router.post("/assistants/{assistant_id}/rag")
async def upload_rag_text(
    assistant_id: UUID,
    session: AsyncSession = Depends(get_db),
    title: str = Form("Document"),
    file: Optional[UploadFile] = File(None),
    text: Optional[str] = Form(None),
):
    p = await session.get(AssistantProfile, assistant_id)
    if not p:
        raise HTTPException(404, "Assistant not found")

    body = ""
    if file is not None:
        raw = await file.read()
        try:
            body = raw.decode("utf-8")
        except UnicodeDecodeError:
            body = raw.decode("utf-8", errors="replace")
    elif text:
        body = text
    else:
        raise HTTPException(400, "Provide either `file` or `text` form field")

    doc = await index_text_document(session, p.id, title=title, body=body)
    if not doc:
        raise HTTPException(400, "Empty document")
    await session.commit()
    return {"document_id": str(doc.id), "title": doc.title}
