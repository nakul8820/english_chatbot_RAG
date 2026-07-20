# Decouple Classification from Reply — Parallel Async LLM Calls

## Current Architecture (How It Works Today)

The chat flow in [conversation_router.py](file:///Users/nakulpatel/Desktop/english-voicebot/routers/conversation_router.py) processes everything **sequentially**:

```
User message → LLM Reply (streamed) → THEN classify intent → THEN detect complaint → save log
```

Specifically:

1. **Reply**: [conversation_router.py L541-549](file:///Users/nakulpatel/Desktop/english-voicebot/routers/conversation_router.py#L541-L549) — streams the LLM reply to the user
2. **Classification**: [conversation_router.py L569-575](file:///Users/nakulpatel/Desktop/english-voicebot/routers/conversation_router.py#L569-L575) — calls `log_interaction()` which internally makes **2 sequential LLM calls**:
   - [classify_user_intent()](file:///Users/nakulpatel/Desktop/english-voicebot/providers/llm_provider.py#L80-L113) → Inquiry / Complaint / Appointment / General
   - [detect_complaint()](file:///Users/nakulpatel/Desktop/english-voicebot/providers/llm_provider.py#L115-L147) → yes/no complaint flag

These 2 classification calls in [analytics_service.py L57-65](file:///Users/nakulpatel/Desktop/english-voicebot/services/analytics_service.py#L57-L65) run **after** the reply finishes, adding ~500-1000ms of latency before the interaction log is saved and the turn completes.

All 3 LLM calls (reply + 2 classification) use the same `GroqLLMProvider` client with the same API key.

## Proposed Changes

The core idea: **fire classification as a background `asyncio.Task` immediately when the user message arrives**, so it runs in parallel with the LLM reply stream. When the reply finishes, we just await the already-running (or already-completed) classification result.

```
User message arrives
    ├── asyncio.Task: classify intent + detect complaint (background)
    └── LLM Reply stream → user (foreground)
         │
         ▼ reply done
    await classification task (usually already done)
    save InteractionLog with both reply + classification
```

### Flow Diagram

```mermaid
sequenceDiagram
    participant User
    participant Router as conversation_router
    participant LLM as GroqLLMProvider
    participant DB as Database

    User->>Router: Send message
    par Parallel Execution
        Router->>LLM: Reply stream (generate_stream_messages)
        LLM-->>Router: Streamed tokens
        Router-->>User: Stream chunks + TTS
    and
        Router->>LLM: classify_user_intent()
        LLM-->>Router: intent result
        Router->>LLM: detect_complaint()
        LLM-->>Router: complaint result
    end
    Router->>DB: Save InteractionLog (reply + classification)
```

---

### Analytics Service

#### [MODIFY] [analytics_service.py](file:///Users/nakulpatel/Desktop/english-voicebot/services/analytics_service.py)

Split into two functions:

1. **`classify_interaction()`** — New function. Only does the LLM classification (intent + complaint detection). Returns a dict `{"intent_category": str, "is_complaint": bool}`. Does NOT touch the database. Can be called as a background task.

2. **`log_interaction()`** — Refactored. Accepts a pre-computed classification dict instead of calling the LLM itself. Just does product extraction + DB save. No more LLM calls inside this function.

```python
# NEW: classification-only function (no DB)
async def classify_interaction(
    user_message: str,
    llm_provider: Optional[GroqLLMProvider] = None,
) -> dict:
    """Run LLM classification. Safe to call as background task."""
    ...

# MODIFIED: now accepts pre-computed classification
async def log_interaction(
    db: AsyncSession,
    conversation_id: uuid.UUID,
    user_message: str,
    bot_response: str,
    classification: Optional[dict] = None,  # NEW param replaces llm_provider
) -> Optional[InteractionLog]:
    ...
```

---

### Conversation Router

#### [MODIFY] [conversation_router.py](file:///Users/nakulpatel/Desktop/english-voicebot/routers/conversation_router.py)

In the WebSocket handler (db_enabled path, ~L468-591):

**Before** the LLM reply stream starts (~L541), launch the classification as a background task:

```python
# Fire classification in background (runs parallel to reply stream)
classify_task = asyncio.create_task(
    classify_interaction(user_text.strip(), llm_provider)
)
```

**After** the reply stream finishes (~L566), await the classification and pass it to `log_interaction`:

```python
# Await the background classification (usually already done by now)
classification = await classify_task

# Log with pre-computed classification (no more LLM calls here)
analytics_log = await log_interaction(
    session, conv.id, user_text.strip(), full_reply,
    classification=classification,
)
```

> [!IMPORTANT]
> The `classify_intent` and `detect_complaint` calls inside classification currently run **sequentially** (one after the other). We could also run those two in parallel with `asyncio.gather()` for even more speedup. Should I do that too, or keep them sequential within the classification task?

---

## No Changes Required

| Component | Reason |
|-----------|--------|
| [llm_provider.py](file:///Users/nakulpatel/Desktop/english-voicebot/providers/llm_provider.py) | `classify_user_intent()` and `detect_complaint()` are already independent async methods. No changes needed. |
| [db/models.py](file:///Users/nakulpatel/Desktop/english-voicebot/db/models.py) | `InteractionLog` schema unchanged. |
| [analytics_router.py](file:///Users/nakulpatel/Desktop/english-voicebot/routers/analytics_router.py) | Read-only endpoints, unaffected. |
| Frontend | Classification is invisible to the client. No frontend changes. |

## Open Questions

> [!IMPORTANT]
> **Parallel inside classification too?** Currently `classify_user_intent` and `detect_complaint` run one after the other (2 sequential Groq API calls). Should I also parallelize those two with `asyncio.gather()` so they run simultaneously? This would cut classification time roughly in half but means 3 concurrent Groq API requests at once (reply + intent + complaint).

## Verification Plan

### Manual Verification
- Start the server, send a chat message, confirm the reply streams normally
- Check logs for `[Analytics] Logged interaction` to verify classification still works
- Compare turn latency before/after — the classification delay should no longer block after the reply stream
