"""
Conversation memory: bounded LLM context via rolling summary + optional RAG.
"""

from __future__ import annotations

import logging
from uuid import UUID
from typing import Optional, Union, List

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AssistantProfile, Conversation, Message

logger = logging.getLogger(__name__)

SUMMARY_EVERY_PAIRS = 10
# Safety cap on recent transcript size (pairs) after last summary fold.
MAX_RECENT_PAIRS_IN_PROMPT = 12


async def get_profile(session: AsyncSession, profile_id: Optional[UUID]) -> Optional[AssistantProfile]:
    if not profile_id:
        return None
    r = await session.get(AssistantProfile, profile_id)
    return r


async def get_or_create_conversation(
    session: AsyncSession,
    conversation_id: Optional[UUID],
    profile_id: Optional[UUID],
) -> Conversation:
    if conversation_id:
        conv = await session.get(Conversation, conversation_id)
        if conv:
            return conv

    conv = Conversation(assistant_profile_id=profile_id, title="Chat")
    session.add(conv)
    await session.flush()
    return conv


async def next_seq(session: AsyncSession, conversation_id: UUID) -> int:
    r = await session.execute(
        select(func.coalesce(func.max(Message.seq), 0)).where(
            Message.conversation_id == conversation_id
        )
    )
    m = r.scalar_one()
    return int(m) + 1


def build_system_prompt(
    *,
    persona: str,
    company: str,
    rolling_summary: str,
    rag_context: str,
    legacy_override: Optional[str],
) -> str:
    if legacy_override and legacy_override.strip():
        base = legacy_override.strip()
    else:
        parts = [
            persona.strip()
            or "You are a helpful assistant.",
            "Speak in natural, connected sentences suitable for text-to-speech.",
            "When providing lists, use bullet points (dash) each on its own line; keep them plain text for TTS.",
            "For price ranges, replace 'L' with 'lakh' and 'Cr' with 'crore'.",
            " Always write phone numbers as digits (e.g., +91 98255 14007). Do not give out digit spellings.",
            "Before answering, internally classify the user's current message as one of: Inquiry, Complaint, Appointment, or General. Tailor your tone and response to that category.",
            "Limit your response to at most five sentences.",
        ]
        if company.strip():
            parts.append("Context about the user or organization:\n" + company.strip())
        base = "\n\n".join(parts)

    if rolling_summary.strip():
        base += "\n\nConversation memory (compressed):\n" + rolling_summary.strip()

    if rag_context.strip():
        base += (
            "\n\nKnowledge base excerpts retrieved for the user's latest question:\n"
            "Use these excerpts as the primary source for company, product, service, "
            "policy, or factual questions. If the answer is not present in the excerpts, "
            "say you do not have that information in the knowledge base.\n"
            + rag_context.strip()
        )

    if "Limit your response" not in base:
        base += "\n\nLimit your response to at most five sentences."
    return base


async def load_recent_messages(
    session: AsyncSession,
    conversation: Conversation,
) -> list[dict]:
    """
    Messages after the last summary fold, capped to MAX_RECENT_PAIRS_IN_PROMPT * 2 turns.
    """
    q = (
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.seq > conversation.summary_upto_seq,
            Message.role.in_(("user", "assistant")),
        )
        .order_by(Message.seq)
    )
    res = await session.execute(q)
    rows = list(res.scalars().all())
    max_msgs = MAX_RECENT_PAIRS_IN_PROMPT * 2
    if len(rows) > max_msgs:
        rows = rows[-max_msgs:]
    return [{"role": m.role, "content": m.content} for m in rows]


async def maybe_fold_summary(
    session: AsyncSession,
    conversation: Conversation,
    summarize_fn,
) -> None:
    """
    After enough full Q/A pairs since last fold, merge transcript into rolling_summary.
    """
    r = await session.execute(
        select(func.count())
        .select_from(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.seq > conversation.summary_upto_seq,
            Message.role.in_(("user", "assistant")),
        )
    )
    n = int(r.scalar_one() or 0)
    pairs = n // 2
    if pairs < SUMMARY_EVERY_PAIRS:
        return

    q = (
        select(Message)
        .where(
            Message.conversation_id == conversation.id,
            Message.seq > conversation.summary_upto_seq,
        )
        .order_by(Message.seq)
    )
    res = await session.execute(q)
    msgs = list(res.scalars().all())
    if len(msgs) < SUMMARY_EVERY_PAIRS * 2:
        return

    lines = []
    for m in msgs:
        who = "User" if m.role == "user" else "Assistant"
        lines.append(f"{who}: {m.content}")

    transcript = "\n".join(lines)
    prev = conversation.rolling_summary or ""

    new_summary = await summarize_fn(previous_summary=prev, transcript=transcript)

    max_seq = max(m.seq for m in msgs)
    conversation.rolling_summary = new_summary.strip()
    conversation.summary_upto_seq = max_seq
