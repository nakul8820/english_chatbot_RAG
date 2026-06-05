import asyncio
import json
import os
import sys
import uuid

ROOT_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT_DIR)

from db.session import init_db, async_session_maker
from routers.analytics_router import _build_analytics_insights
from services.analytics_service import log_interaction, analyze_message

SAMPLE_CONVERSATIONS = [
    {
        "conversation_id": uuid.uuid4(),
        "turns": [
            {
                "user": "Can you tell me about the Polki diamond necklace from the Aura of Infinity collection?",
                "bot": "Our Aura of Infinity Polki diamond necklaces feature hand-cut diamonds in a timeless design."
            },
            {
                "user": "What are the care instructions for these gemstones?",
                "bot": "We recommend storing them separately and avoiding harsh chemicals."
            },
        ],
    },
    {
        "conversation_id": uuid.uuid4(),
        "turns": [
            {
                "user": "I want to book a viewing appointment for the Sahebzadi and Silver Reverie collections.",
                "bot": "I can schedule a private viewing for the Sahebzadi and Silver Reverie pieces this week."
            }
        ],
    },
    {
        "conversation_id": uuid.uuid4(),
        "turns": [
            {
                "user": "Do you have emerald bracelets or sapphire earrings available?",
                "bot": "Yes, our latest collection includes emerald bracelets and sapphire drop earrings."
            },
            {
                "user": "I had a bad experience with the salesperson at the store. Can I speak to the manager?",
                "bot": "I'm sorry to hear that. I can connect you with store management right away."
            }
        ],
    },
    {
        "conversation_id": uuid.uuid4(),
        "turns": [
            {
                "user": "Tell me more about the craftsmanship behind your Garden of Dreams pieces.",
                "bot": "Garden of Dreams is inspired by delicate floral motifs and hand-polished finishes."
            }
        ],
    },
    {
        "conversation_id": uuid.uuid4(),
        "turns": [
            {
                "user": "How long does it take to custom order a ruby pendant?",
                "bot": "Custom ruby pendants typically take 4-6 weeks from order to delivery."
            }
        ],
    },
]

async def run_mock_analytics():
    await init_db()
    print("Initializing mock analytics data...")

    async with async_session_maker() as session:
        for convo in SAMPLE_CONVERSATIONS:
            conv_id = convo["conversation_id"]
            for turn in convo["turns"]:
                user_message = turn["user"]
                bot_response = turn["bot"]
                intent, products, is_complaint = analyze_message(user_message)
                print(f"Logging: {user_message}\n  -> Intent: {intent}, Products: {products}, Complaint: {is_complaint}\n")
                await log_interaction(session, conv_id, user_message, bot_response)

        print("\nFetching aggregated analytics insights...\n")
        insights = await _build_analytics_insights(session)
        print(json.dumps(insights, indent=2))

if __name__ == "__main__":
    asyncio.run(run_mock_analytics())
