import re
import json
import uuid
import asyncio
import logging
from typing import Optional
from sqlalchemy.ext.asyncio import AsyncSession
from db.models import InteractionLog
from providers.llm_provider import GroqLLMProvider

logger = logging.getLogger(__name__)

# Keyword registries remain for product detection only.
GEMSTONES = ["diamond", "emerald", "ruby", "sapphire", "pearl", "polki"]
JEWELRY_ITEMS = ["necklace", "earring", "ring", "bangle", "pendant", "bracelet"]
COLLECTIONS = [
    "aura of infinity", 
    "petals of panache", 
    "garden of dreams", 
    "velocita rosso", 
    "sahebzadi", 
    "silver reverie"
]

def extract_product_mentions(user_message: str) -> list[str]:
    """Extract jewelry product and collection mentions from the user's message."""
    msg_lower = user_message.lower()
    found_products = []

    for gem in GEMSTONES:
        if re.search(rf"\b{re.escape(gem)}s?\b", msg_lower):
            found_products.append(gem)

    for item in JEWELRY_ITEMS:
        if re.search(rf"\b{re.escape(item)}s?\b", msg_lower):
            found_products.append(item)

    for coll in COLLECTIONS:
        if re.search(rf"\b{re.escape(coll)}\b", msg_lower):
            found_products.append(coll)

    return list(set(found_products))


def build_classification_context(recent_messages: list[dict], *, max_turns: int = 4) -> str:
    """Condense recent conversation turns so classifiers can interpret short replies.

    This helps cases like "yes", "no", or "sure" where the intended meaning
    depends on the assistant's latest question or suggested follow-up.
    """
    if not recent_messages:
        return ""

    trimmed = recent_messages[-max_turns * 2 :]
    lines: list[str] = []
    for message in trimmed:
        role = (message.get("role") or "").strip().lower()
        content = (message.get("content") or "").strip()
        if not content:
            continue
        label = "Assistant" if role == "assistant" else "User" if role == "user" else role.title() or "Message"
        lines.append(f"{label}: {content}")

    return "\n".join(lines)


async def classify_interaction(
    user_message: str,
    llm_provider: Optional[GroqLLMProvider] = None,
    *,
    context: str = "",
) -> dict:
    """Run LLM classification (intent + complaint detection) without touching the DB.

    Safe to call as an ``asyncio.Task`` background job.  Both classification
    sub-calls are fired in parallel via ``asyncio.gather`` for speed.

    Returns:
        {"intent_category": str, "is_complaint": bool}
    """
    if llm_provider is None:
        return {"intent_category": "General", "is_complaint": False}

    try:
        # Fire both classifiers in parallel
        intent_coro = llm_provider.classify_user_intent(user_message, context=context)
        complaint_coro = llm_provider.detect_complaint(user_message, context=context)
        intent_category, has_complaint = await asyncio.gather(
            intent_coro, complaint_coro
        )

        if intent_category not in {"Inquiry", "Complaint", "Appointment", "General"}:
            intent_category = "General"

        is_complaint = has_complaint or intent_category == "Complaint"

        return {"intent_category": intent_category, "is_complaint": is_complaint}
    except Exception as e:
        logger.error("[Analytics] Classification failed: %s", e)
        return {"intent_category": "General", "is_complaint": False}


async def log_interaction(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    user_message: str,
    bot_response: str,
    classification: Optional[dict] = None,
) -> Optional[InteractionLog]:
    """Save a user-bot interaction log to the database.

    Args:
        classification: Pre-computed dict from ``classify_interaction()``.
                        If ``None``, defaults to General / no-complaint.
    """
    try:
        products_list = extract_product_mentions(user_message)

        if classification:
            intent_category = classification.get("intent_category", "General")
            is_complaint = classification.get("is_complaint", False)
        else:
            intent_category = "General"
            is_complaint = False

        log_entry = InteractionLog(
            conversation_id=conversation_id,
            user_message=user_message,
            bot_response=bot_response,
            intent_category=intent_category,
            products_inquired=json.dumps(products_list),
            is_complaint=is_complaint
        )
        
        db.add(log_entry)
        await db.commit()
        logger.info(
            "[Analytics] Logged interaction for conv=%s, intent=%s, is_complaint=%s", 
            conversation_id, intent_category, is_complaint
        )
        return log_entry
    except Exception as e:
        logger.error("[Analytics] Failed to save interaction log: %s", e)
        # Rollback session to prevent poisoning subsequent operations
        await db.rollback()
        return None
