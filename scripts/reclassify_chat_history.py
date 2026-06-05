import asyncio
import json
import os
import sys

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from sqlalchemy import select

from db.session import async_session_maker
from db.models import Conversation, Message, InteractionLog
from providers.llm_provider import GroqLLMProvider
from services.analytics_service import extract_product_mentions

VALID_INTENTS = {"Inquiry", "Complaint", "Appointment", "General"}


def summarize_change(existing: InteractionLog, intent: str, products: list[str], is_complaint: bool) -> bool:
    updated = False
    if existing.intent_category != intent:
        existing.intent_category = intent
        updated = True
    products_json = json.dumps(products)
    if existing.products_inquired != products_json:
        existing.products_inquired = products_json
        updated = True
    if existing.is_complaint != is_complaint:
        existing.is_complaint = is_complaint
        updated = True
    return updated


async def reclassify_chat_history() -> None:
    llm_provider = GroqLLMProvider()
    if not llm_provider.is_available:
        print("WARNING: GROQ_API_KEY is not set. All intents will default to General.")

    async with async_session_maker() as session:
        print("Loading conversations from the database...")
        result = await session.execute(select(Conversation.id))
        conversation_ids = [row[0] for row in result.fetchall()]

        if not conversation_ids:
            print("No conversations found in the database.")
            return

        total_created = 0
        total_updated = 0
        total_skipped = 0
        total_pairs = 0

        for conversation_id in conversation_ids:
            message_result = await session.execute(
                select(Message)
                .where(Message.conversation_id == conversation_id)
                .order_by(Message.seq)
            )
            messages = [row[0] for row in message_result.fetchall()]

            for index, message in enumerate(messages):
                if message.role.lower() != "user":
                    continue

                # Find the next bot reply for this user message.
                bot_response = None
                for next_message in messages[index + 1 :]:
                    if next_message.role.lower() in {"bot", "assistant"}:
                        bot_response = next_message.content
                        break

                if bot_response is None:
                    total_skipped += 1
                    continue

                total_pairs += 1
                user_message = message.content
                intent = await llm_provider.classify_user_intent(user_message) if llm_provider.is_available else "General"
                if intent not in VALID_INTENTS:
                    intent = "General"

                products = extract_product_mentions(user_message)
                is_complaint = intent == "Complaint"

                log_query = await session.execute(
                    select(InteractionLog)
                    .where(
                        InteractionLog.conversation_id == conversation_id,
                        InteractionLog.user_message == user_message,
                        InteractionLog.bot_response == bot_response,
                    )
                )
                existing_log = log_query.scalar_one_or_none()

                if existing_log:
                    if summarize_change(existing_log, intent, products, is_complaint):
                        total_updated += 1
                else:
                    new_log = InteractionLog(
                        conversation_id=conversation_id,
                        user_message=user_message,
                        bot_response=bot_response,
                        intent_category=intent,
                        products_inquired=json.dumps(products),
                        is_complaint=is_complaint,
                    )
                    session.add(new_log)
                    total_created += 1

        await session.commit()

        print("Reclassification complete.")
        print(f"Conversations scanned: {len(conversation_ids)}")
        print(f"User/bot pairs processed: {total_pairs}")
        print(f"New analytics logs created: {total_created}")
        print(f"Existing analytics logs updated: {total_updated}")
        print(f"Skipped incomplete pairs: {total_skipped}")


if __name__ == "__main__":
    asyncio.run(reclassify_chat_history())
