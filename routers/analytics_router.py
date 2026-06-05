import json
from collections import Counter
from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func, desc
from db.session import get_session
from db.models import InteractionLog, Conversation, Message

router = APIRouter(prefix="/api/analytics", tags=["Analytics"])

async def _get_total_interactions(db: AsyncSession) -> int:
    query = select(func.count(InteractionLog.id))
    res = await db.execute(query)
    return res.scalar() or 0

async def _get_total_conversations(db: AsyncSession) -> int:
    query = select(func.count(func.distinct(InteractionLog.conversation_id)))
    res = await db.execute(query)
    return res.scalar() or 0

async def _get_total_complaints(db: AsyncSession) -> int:
    query = select(func.count(InteractionLog.id)).where(InteractionLog.is_complaint == True)
    res = await db.execute(query)
    return res.scalar() or 0

async def _get_intent_breakdown(db: AsyncSession) -> dict[str, int]:
    query = select(InteractionLog.intent_category, func.count(InteractionLog.id)).group_by(InteractionLog.intent_category)
    res = await db.execute(query)
    return {category: count for category, count in res.all()}

async def _get_product_inquiry_ranking(db: AsyncSession) -> dict[str, int]:
    query = select(InteractionLog.products_inquired).where(InteractionLog.products_inquired != None)
    res = await db.execute(query)
    all_rows = res.scalars().all()

    counter = Counter()
    for row in all_rows:
        try:
            products = json.loads(row)
            if isinstance(products, list):
                counter.update(products)
        except Exception:
            continue
    return dict(counter.most_common())

async def _build_analytics_insights(db: AsyncSession) -> dict:
    total_interactions = await _get_total_interactions(db)
    total_conversations = await _get_total_conversations(db)
    total_complaints = await _get_total_complaints(db)
    intent_breakdown = await _get_intent_breakdown(db)
    product_inquiry_ranking = await _get_product_inquiry_ranking(db)

    complaint_rate = (total_complaints / total_interactions) if total_interactions > 0 else 0.0

    return {
        "total_interactions": total_interactions,
        "total_conversations": total_conversations,
        "total_complaints": total_complaints,
        "complaint_rate": round(complaint_rate, 4),
        "intent_breakdown": intent_breakdown,
        "product_inquiry_ranking": product_inquiry_ranking,
    }

@router.get("/summary")
async def get_summary(db: AsyncSession = Depends(get_session)):
    """Return high-level interaction logs summary stats."""
    insights = await _build_analytics_insights(db)
    return {
        key: insights[key]
        for key in [
            "total_interactions",
            "total_conversations",
            "total_complaints",
            "complaint_rate",
            "intent_breakdown",
        ]
    }

@router.get("/insights")
async def get_insights(db: AsyncSession = Depends(get_session)):
    """Return combined analytics insights including product and intent counts."""
    return await _build_analytics_insights(db)

@router.get("/products")
async def get_products_summary(db: AsyncSession = Depends(get_session)):
    """Return product mentions aggregated ranking list."""
    # Retrieve all products_inquired JSON strings
    query = select(InteractionLog.products_inquired).where(InteractionLog.products_inquired != None)
    res = await db.execute(query)
    all_rows = res.scalars().all()
    
    counter = Counter()
    for row in all_rows:
        try:
            products = json.loads(row)
            if isinstance(products, list):
                counter.update(products)
        except Exception:
            continue
            
    # Sort and return most common
    return {
        "product_inquiry_ranking": dict(counter.most_common())
    }

@router.get("/complaints")
async def get_complaints(db: AsyncSession = Depends(get_session)):
    """Return all logs flagged as customer complaints."""
    query = select(InteractionLog).where(InteractionLog.is_complaint == True).order_by(InteractionLog.created_at.desc())
    res = await db.execute(query)
    logs = res.scalars().all()
    
    return [
        {
            "id": str(log.id),
            "conversation_id": str(log.conversation_id),
            "user_message": log.user_message,
            "bot_response": log.bot_response,
            "created_at": log.created_at.isoformat()
        }
        for log in logs
    ]


@router.get("/complaints-with-history")
async def get_complaints_with_history(db: AsyncSession = Depends(get_session)):
    """Return complaints with linked conversation history."""
    query = select(InteractionLog).where(InteractionLog.is_complaint == True).order_by(desc(InteractionLog.created_at))
    res = await db.execute(query)
    logs = res.scalars().all()
    
    result = []
    for log in logs:
        conv_query = select(Message).where(Message.conversation_id == log.conversation_id).order_by(Message.seq)
        conv_res = await db.execute(conv_query)
        messages = conv_res.scalars().all()
        
        result.append({
            "log_id": str(log.id),
            "conversation_id": str(log.conversation_id),
            "user_message": log.user_message,
            "bot_response": log.bot_response,
            "intent_category": log.intent_category,
            "created_at": log.created_at.isoformat(),
            "conversation": [
                {"role": m.role, "content": m.content, "seq": m.seq}
                for m in messages
            ]
        })
    
    return result


@router.get("/inquiries-with-history")
async def get_inquiries_with_history(db: AsyncSession = Depends(get_session)):
    """Return inquiries with linked conversation history."""
    query = select(InteractionLog).where(
        InteractionLog.intent_category.in_({"Inquiry", "Appointment"})
    ).order_by(desc(InteractionLog.created_at))
    res = await db.execute(query)
    logs = res.scalars().all()
    
    result = []
    for log in logs:
        conv_query = select(Message).where(Message.conversation_id == log.conversation_id).order_by(Message.seq)
        conv_res = await db.execute(conv_query)
        messages = conv_res.scalars().all()
        
        products = json.loads(log.products_inquired or "[]")
        
        result.append({
            "log_id": str(log.id),
            "conversation_id": str(log.conversation_id),
            "user_message": log.user_message,
            "bot_response": log.bot_response,
            "intent_category": log.intent_category,
            "products_inquired": products,
            "created_at": log.created_at.isoformat(),
            "conversation": [
                {"role": m.role, "content": m.content, "seq": m.seq}
                for m in messages
            ]
        })
    
    return result


@router.get("/timeline")
async def get_timeline_data(db: AsyncSession = Depends(get_session)):
    """Return time-series data for charting (daily counts of complaints, inquiries, etc)."""
    query = select(InteractionLog).order_by(InteractionLog.created_at)
    res = await db.execute(query)
    logs = res.scalars().all()
    
    daily_stats = {}
    for log in logs:
        date_key = log.created_at.date().isoformat()
        if date_key not in daily_stats:
            daily_stats[date_key] = {
                "total": 0,
                "complaints": 0,
                "inquiries": 0,
                "appointments": 0,
                "general": 0
            }
        
        daily_stats[date_key]["total"] += 1
        if log.is_complaint:
            daily_stats[date_key]["complaints"] += 1
        
        if log.intent_category == "Inquiry":
            daily_stats[date_key]["inquiries"] += 1
        elif log.intent_category == "Appointment":
            daily_stats[date_key]["appointments"] += 1
        elif log.intent_category == "General":
            daily_stats[date_key]["general"] += 1
    
    return {
        "data": [
            {"date": date, **stats}
            for date, stats in sorted(daily_stats.items())
        ]
    }
