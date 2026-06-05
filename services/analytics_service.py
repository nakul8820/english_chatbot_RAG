import re
import json
import uuid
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

async def log_interaction(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    user_message: str,
    bot_response: str,
    llm_provider: Optional[GroqLLMProvider] = None,
) -> Optional[InteractionLog]:
    """Classify and save a user-bot interaction log to the database."""
    try:
        products_list = extract_product_mentions(user_message)

        intent_category = "General"
        is_complaint = False

        if llm_provider is not None:
            # Get primary intent
            intent_category = await llm_provider.classify_user_intent(user_message)
            if intent_category not in {"Inquiry", "Complaint", "Appointment", "General"}:
                intent_category = "General"

            # Independently detect complaint even if intent is Inquiry or General
            has_complaint = await llm_provider.detect_complaint(user_message)
            is_complaint = has_complaint or intent_category == "Complaint"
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
