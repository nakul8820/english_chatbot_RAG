# main.py
# ─────────────────────────────────────────────────────────────
# Entry point for the English Voicebot FastAPI application.
# Serves the voice chat interface and manages STT/TTS routes.
# ─────────────────────────────────────────────────────────────

import os
from dotenv import load_dotenv
load_dotenv()

from contextlib import asynccontextmanager
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from core.factory import get_stt_provider, get_tts_provider
from routers import stt_router, tts_router, conversation_router, assistant_router, rag_router, analytics_router
from monitor.stats import Stats
from db.session import init_db
# RAGProvider is imported lazily to avoid heavy dependencies at startup

# ── Environment Setup ──
# Force Piper and Whisper models to resolve paths properly
PROJECT_ROOT = os.path.dirname(os.path.abspath(__file__))
os.environ["TTS_HOME"] = os.path.join(PROJECT_ROOT, "models", "tts")
os.environ["XDG_DATA_HOME"] = os.path.join(PROJECT_ROOT, "models")


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Lifespan context manager for startup and shutdown execution."""
    # ── STARTUP ──
    print("Starting English Voicebot application...")

    # Load providers via factory
    stt = get_stt_provider()
    tts = get_tts_provider()

    # Pass providers to routers so routes can use them
    stt_router.init(stt)
    tts_router.init(tts)

    # Initialize tested ChromaDB RAG pipeline once and share it with routes.
    app.state.rag_enabled = False
    try:
        from providers.rag_provider import RAGProvider as _RAGProvider
        rag = _RAGProvider(
            persist_directory=os.path.join(PROJECT_ROOT, "rag_db"),
            collection_name="voicebot_knowledge",
        )
        rag_router.init(rag)
        app.state.rag_enabled = True
        status = rag.get_status()
        print(
            "RAG ready "
            f"({status['document_count']} chunks in {status['collection_name']})."
        )
    except Exception as e:
        print(f"RAG init failed; retrieval disabled until fixed: {e}")

    # Initialize SQLite/PostgreSQL local chat history database
    app.state.db_enabled = False
    try:
        await init_db()
        app.state.db_enabled = True
        print("Database ready (conversations + chat memory enabled).")
    except Exception as e:
        print(f"Database init failed; conversation memory disabled: {e}")

    print("All models loaded. App is ready.")
    print("Open http://localhost:8000 in your browser.")

    yield   # App runs here

    # ── SHUTDOWN ──
    print("Shutting down English Voicebot application.")


# Initialize FastAPI
app = FastAPI(
    title="English Voice Chatbot",
    description="Local offline STT (Whisper-CPP) and TTS (Piper) voice chatbot",
    version="1.0.0",
    lifespan=lifespan
)

# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Register routers
app.include_router(stt_router.router)
app.include_router(tts_router.router)
app.include_router(conversation_router.router)
app.include_router(assistant_router.router)
app.include_router(rag_router.rag_router)
app.include_router(analytics_router.router)

# ── Performance and System Stats Endpoints ───────────────────────────────────
@app.get("/api/stats")
async def get_stats():
    """Returns averages of all recorded STT/TTS requests."""
    return Stats.summary()

@app.get("/api/system")
async def get_system_stats():
    """Returns live system CPU and RAM usage."""
    return Stats.get_system_stats()

# Serve static frontend UI (index.html, conversation.html) at the root
app.mount(
    "/",
    StaticFiles(directory="static", html=True),
    name="static"
)
