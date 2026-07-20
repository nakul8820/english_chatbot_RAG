import os
import logging
from typing import Any

from groq import AsyncGroq

logger = logging.getLogger(__name__)


class GroqLLMProvider:
    """
    Groq chat completions. Requires GROQ_API_KEY.
    """

    def __init__(self, model: str = "llama-3.1-8b-instant"):
        self.api_key = os.environ.get("GROQ_API_KEY")
        if not self.api_key:
            logger.warning("GROQ_API_KEY is not set. LLM streaming will fail.")
            self.client = None
        else:
            try:
                import httpx
                # Manually create the client to bypass the internal wrapper bug
                http_client = httpx.AsyncClient(timeout=60.0)
                self.client = AsyncGroq(api_key=self.api_key, http_client=http_client)
            except Exception as e:
                logger.error(f"Failed to init Groq with custom client: {e}")
                self.client = AsyncGroq(api_key=self.api_key)

        self.model = model
        self.summary_model = os.environ.get("GROQ_SUMMARY_MODEL", model)

    @property
    def is_available(self) -> bool:
        return self.client is not None

    async def generate_stream(self, system_prompt: str, user_text: str):
        """Single-turn stream (legacy)."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_text},
        ]
        async for t in self.generate_stream_messages(messages, temperature=0.7):
            yield t

    async def classify_rag_intent(self, user_text: str) -> bool:
        if not self.client:
            return False

        system = (
            "You are an intent classifier for RAG retrieval. "
            "Decide whether the user's query should use the knowledge base "
            "(RAG) or should skip RAG and answer from conversation/memory/context only."
        )
        user = (
            f"User query: \"{user_text.strip()}\"\n\n"
            "If this is a factual/company/service question, answer exactly: YES.\n"
            "If this is a personal/memory/meta question, answer exactly: NO.\n"
            "Do not add any extra words."
        )

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.0,
                max_tokens=8,
            )
            text = (resp.choices[0].message.content or "").strip().lower()
            return text.startswith("yes")
        except Exception as e:
            logger.warning("RAG classifier failed: %s", e)
            return False

    async def classify_user_intent(self, user_text: str, *, context: str = "") -> str:
        if not self.client:
            return "General"

        system = (
            "You are a customer request intent classifier. "
            "Read the user's message and choose exactly one category: Inquiry, Complaint, Appointment, General. "
            "Only answer with one of these words and nothing else. "
            "If the user's message is a short reply like yes, no, okay, sure, or maybe, use the conversation context to infer what it is answering."
        )
        context_block = f"Conversation context:\n{context.strip()}\n\n" if context.strip() else ""
        user = (
            f"{context_block}"
            f"User message: \"{user_text.strip()}\"\n\n"
            "If the user is asking about products, services, prices, or details, answer: Inquiry.\n"
            "If the user is reporting a bad experience, poor service, or dissatisfaction, answer: Complaint.\n"
            "If the user wants to book, visit, schedule, or arrange an appointment, answer: Appointment.\n"
            "Otherwise answer: General."
        )

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.0,
                max_tokens=6,
            )
            intent = (resp.choices[0].message.content or "").strip()
            return intent.capitalize() if intent else "General"
        except Exception as e:
            logger.warning("User intent classifier failed: %s", e)
            return "General"

    async def detect_complaint(self, user_text: str, *, context: str = "") -> bool:
        """Independently detect if message contains complaint/dissatisfaction, regardless of main intent."""
        if not self.client:
            return False

        system = (
            "You are a complaint detector. "
            "Determine if the user's message expresses dissatisfaction, complaint, or bad experience. "
            "Answer only 'yes' or 'no'. "
            "If the user's message is a short reply like yes, no, okay, sure, or maybe, use the conversation context to infer whether the reply indicates dissatisfaction."
        )
        context_block = f"Conversation context:\n{context.strip()}\n\n" if context.strip() else ""
        user = (
            f"{context_block}"
            f"Message: \"{user_text.strip()}\"\n\n"
            "Does this message contain a complaint, bad experience report, or dissatisfaction?\n"
            "Answer only 'yes' or 'no'."
        )

        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]

        try:
            resp = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                temperature=0.0,
                max_tokens=3,
            )
            result = (resp.choices[0].message.content or "").strip().lower()
            return result.startswith("yes")
        except Exception as e:
            logger.warning("Complaint detector failed: %s", e)
            return False

    async def generate_stream_messages(
        self,
        messages: list[dict[str, Any]],
        *,
        temperature: float = 0.7,
    ):
        if not self.client:
            logger.warning("GROQ_API_KEY missing. Using Mock English response.")
            yield "User, your Groq API key is not set. "
            yield "Please check your environment variables. "
            yield "In the meantime, I can assist you in English mock mode!"
            return

        try:
            # Log request details for debugging
            logger.debug("Generating stream with %d messages, model=%s", len(messages), self.model)
            stream = await self.client.chat.completions.create(
                model=self.model,
                messages=messages,
                stream=True,
                temperature=temperature,
            )
            yielded = False
            async for chunk in stream:
                token = chunk.choices[0].delta.content
                if token:
                    yielded = True
                    yield token
            if not yielded:
                logger.warning("Groq stream yielded no content; providing fallback response.")
                yield "I'm sorry, I couldn't generate a response at this time."
        except Exception as e:
            logger.error(f"Groq API Error: {e}")
            yield f"Error: Groq API: {e}"

    async def summarize_conversation(self, *, previous_summary: str, transcript: str) -> str:
        """Merge prior memory with a block of transcript (non-streaming)."""
        if not self.client:
            return (previous_summary or "").strip()

        system = (
            "You compress ongoing dialog into a concise memory block for the next model turn. "
            "Retain names, decisions, preferences, constraints, and open threads. "
            "Use short bullets or short paragraphs. Max ~600 words. "
            "Do not invent facts."
        )
        user = (
            f"Previous memory:\n{previous_summary or '(none)'}\n\n"
            f"New transcript to fold in:\n{transcript}\n\n"
            "Produce updated memory text only."
        )
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        try:
            resp = await self.client.chat.completions.create(
                model=self.summary_model,
                messages=messages,
                temperature=0.2,
                max_tokens=1024,
            )
            text = resp.choices[0].message.content or ""
            return text.strip()
        except Exception as e:
            logger.error(f"Groq summarize error: {e}")
            tail = transcript[-4000:] if len(transcript) > 4000 else transcript
            merged = (previous_summary or "").strip()
            if merged:
                return merged + "\n\n(latest transcript excerpt)\n" + tail
            return tail
