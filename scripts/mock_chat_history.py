#!/usr/bin/env python3
"""
Mock chat history script: Create realistic sample conversations + messages in the database.
Tests /api/conversations and /api/conversations/{id}/messages endpoints.
"""

import asyncio
import json
from datetime import datetime, timedelta
from uuid import uuid4
from sqlalchemy.ext.asyncio import AsyncSession

# Add parent directory to path so we can import from project root
import sys
import os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from db.session import async_session_maker
from db.models import Conversation, Message, AssistantProfile


async def create_mock_data():
    """Create realistic sample conversations with messages."""
    async with async_session_maker() as session:
        
        # Create a sample assistant profile
        profile = AssistantProfile(
            id=uuid4(),
            name="Mirwah Zara Bot",
            persona_text="You are a helpful jewelry consultant for Mirwah Zara, specializing in diamonds and jewelry.",
            company_context_text="Mirwah Zara is a luxury jewelry brand offering diamonds, bridal collections, and fine jewelry.",
            rag_enabled=True,
            llm_temperature=0.7
        )
        session.add(profile)
        await session.flush()
        
        # Sample conversation 1: Diamond inquiry
        conv1 = Conversation(
            id=uuid4(),
            assistant_profile_id=profile.id,
            title="Diamond Inquiry - Engagement Ring",
            rolling_summary="Customer interested in solitaire diamond engagement rings with GIA certification.",
            summary_upto_seq=0,
            created_at=datetime.utcnow() - timedelta(days=5),
            updated_at=datetime.utcnow() - timedelta(days=5)
        )
        session.add(conv1)
        await session.flush()
        
        # Messages for conversation 1
        messages_conv1 = [
            Message(
                id=uuid4(),
                conversation_id=conv1.id,
                role="user",
                content="Hi, I'm looking for a diamond engagement ring. Do you have solitaire options?",
                seq=1,
                created_at=datetime.utcnow() - timedelta(days=5, hours=2)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv1.id,
                role="assistant",
                content="Absolutely! We specialize in stunning solitaire engagement rings. Our collection features GIA-certified diamonds ranging from 0.5 to 3 carats. What is your budget and preferred diamond shape?",
                seq=2,
                created_at=datetime.utcnow() - timedelta(days=5, hours=1, minutes=55)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv1.id,
                role="user",
                content="I like round brilliant cuts. Budget is around 2-3 lakh rupees.",
                seq=3,
                created_at=datetime.utcnow() - timedelta(days=5, hours=1, minutes=50)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv1.id,
                role="assistant",
                content="Perfect! Round brilliant diamonds are timeless. In the 2-3 lakh range, we have excellent 0.7-1.2 carat options with VS1 clarity and G-H color grades. These represent great value. Would you like to visit our showroom or need more details?",
                seq=4,
                created_at=datetime.utcnow() - timedelta(days=5, hours=1, minutes=40)
            ),
        ]
        session.add_all(messages_conv1)
        await session.flush()
        
        # Sample conversation 2: General inquiry about bridal collections
        conv2 = Conversation(
            id=uuid4(),
            assistant_profile_id=profile.id,
            title="Bridal Collection Query",
            rolling_summary="Customer exploring Mirwah Zara bridal jewelry sets and customization options.",
            summary_upto_seq=0,
            created_at=datetime.utcnow() - timedelta(days=2),
            updated_at=datetime.utcnow() - timedelta(days=2)
        )
        session.add(conv2)
        await session.flush()
        
        messages_conv2 = [
            Message(
                id=uuid4(),
                conversation_id=conv2.id,
                role="user",
                content="Can I see bridal sets? My wedding is in 3 months.",
                seq=1,
                created_at=datetime.utcnow() - timedelta(days=2, hours=3)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv2.id,
                role="assistant",
                content="Congratulations on your upcoming wedding! We have beautiful bridal sets in traditional and contemporary designs. Since you're on a timeline, we can work with you on expedited customization. Would you prefer gold, platinum, or a mixed metal design?",
                seq=2,
                created_at=datetime.utcnow() - timedelta(days=2, hours=2, minutes=55)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv2.id,
                role="user",
                content="I like gold. Traditional Mirwah style please.",
                seq=3,
                created_at=datetime.utcnow() - timedelta(days=2, hours=2, minutes=50)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv2.id,
                role="assistant",
                content="Excellent choice! Our traditional Mirwah bridal sets in gold feature intricate craftsmanship. Price ranges from 1.5 crore to 2.5 crore depending on diamond and gemstone specifications. I can arrange a consultation with our master jeweler. Shall I book an appointment?",
                seq=4,
                created_at=datetime.utcnow() - timedelta(days=2, hours=2, minutes=40)
            ),
        ]
        session.add_all(messages_conv2)
        await session.flush()
        
        # Sample conversation 3: General visit inquiry
        conv3 = Conversation(
            id=uuid4(),
            assistant_profile_id=profile.id,
            title="Visit Information",
            rolling_summary="Customer asking about store location and visiting hours.",
            summary_upto_seq=0,
            created_at=datetime.utcnow() - timedelta(hours=12),
            updated_at=datetime.utcnow() - timedelta(hours=12)
        )
        session.add(conv3)
        await session.flush()
        
        messages_conv3 = [
            Message(
                id=uuid4(),
                conversation_id=conv3.id,
                role="user",
                content="Where are you located? Can I visit today?",
                seq=1,
                created_at=datetime.utcnow() - timedelta(hours=11)
            ),
            Message(
                id=uuid4(),
                conversation_id=conv3.id,
                role="assistant",
                content="Our flagship showroom is located in the heart of the city. We're open 10 AM to 7 PM Monday through Saturday. For an exclusive consultation, I recommend booking in advance so our specialists can dedicate time to you.",
                seq=2,
                created_at=datetime.utcnow() - timedelta(hours=10, minutes=55)
            ),
        ]
        session.add_all(messages_conv3)
        await session.flush()
        
        await session.commit()
        print("✓ Created 3 sample conversations with 10 total messages")
        return [conv1.id, conv2.id, conv3.id]


async def test_endpoints(conversation_ids):
    """Test both conversation endpoints."""
    import httpx
    
    base_url = "http://localhost:8000"
    
    print("\n" + "="*80)
    print("TESTING ENDPOINTS")
    print("="*80)
    
    async with httpx.AsyncClient() as client:
        # Test 1: Get all conversations
        print("\n[TEST 1] GET /api/conversations")
        print("-" * 80)
        res = await client.get(f"{base_url}/api/conversations")
        conversations = res.json()
        print(f"Status: {res.status_code}")
        print(f"Total conversations: {len(conversations)}")
        print("\nConversations summary:")
        for conv in conversations[:5]:
            print(f"  • {conv['title']} (ID: {conv['id'][:8]}...)")
            print(f"    Created: {conv['created_at']}")
            print(f"    Messages: {conv['message_count']}")
        
        # Test 2: Get messages for first conversation
        if conversation_ids:
            print(f"\n[TEST 2] GET /api/conversations/{{id}}/messages")
            print("-" * 80)
            conv_id = str(conversation_ids[0])
            res = await client.get(f"{base_url}/api/conversations/{conv_id}/messages")
            data = res.json()
            print(f"Status: {res.status_code}")
            
            conv = data["conversation"]
            print(f"\nConversation: {conv['title']}")
            print(f"ID: {conv['id']}")
            print(f"Created: {conv['created_at']}")
            print(f"Updated: {conv['updated_at']}")
            print(f"Summary sequence: {conv['summary_upto_seq']}")
            
            print(f"\nMessages ({len(data['messages'])} total):")
            print("-" * 80)
            for msg in data["messages"]:
                role_display = msg["role"].upper()
                content_preview = msg["content"][:70].replace("\n", " ")
                print(f"[Seq {msg['seq']}] {role_display}: {content_preview}")
                if len(msg["content"]) > 70:
                    print(f"        ...{msg['content'][-40:]}")


async def main():
    print("="*80)
    print("MOCK CHAT HISTORY TEST")
    print("="*80)
    print("\nSeeding database with sample conversations and messages...")
    
    try:
        conversation_ids = await create_mock_data()
        print("\n✓ Database seeded successfully!")
        
        # Give a brief pause, then test endpoints
        await asyncio.sleep(1)
        await test_endpoints(conversation_ids)
        
        print("\n" + "="*80)
        print("VISUALIZATION URL")
        print("="*80)
        print("\nOpen your browser to: http://localhost:8000/chat_history.html")
        print("This page will load the sample conversations and display them in a table.")
        print("="*80)
        
    except Exception as e:
        print(f"✗ Error: {e}")
        import traceback
        traceback.print_exc()


if __name__ == "__main__":
    asyncio.run(main())
