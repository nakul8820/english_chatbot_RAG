import json
import base64
import logging
import time
import asyncio
import io
import wave
from uuid import UUID
from typing import Optional, Union, List

from fastapi import APIRouter, WebSocket, WebSocketDisconnect
from fastapi import Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import selectinload
from sqlalchemy.ext.asyncio import AsyncSession
from db.session import get_session
from db.models import Conversation, Message

from db.models import Message
from db.session import async_session_maker
from providers.llm_provider import GroqLLMProvider
import re
from services.conversation_service import (
    build_system_prompt,
    get_or_create_conversation,
    get_profile,
    load_recent_messages,
    maybe_fold_summary,
    next_seq,
)
from services.tts_chunking import chunk_for_natural_speech, expand_abbreviations_for_tts, convert_digit_spellings_to_digits_in_chunk
from services.analytics_service import build_classification_context, classify_interaction, log_interaction
from routers.rag_router import get_rag_provider
from core.factory import _load_config

def preprocess_text(text: str) -> str:
    """Apply formatting rules for TTS output.
    - Convert Indian numeric formats (e.g., ₹5,00,000) to "5 lakh" and "₹1,00,00,000" to "1 crore".
    - Replace price units 'L'/'l' with "lakh" and 'Cr'/'cr' with "crore".
    - Convert numbered lists to dash‑bulleted lines.
    - Spell out phone numbers digit‑by‑digit, preserving leading '+'.
    """
    # First, convert any digit spellings back to digits (in case LLM outputs them)
    # This handles: "nine eight two five five one four zero zero seven" → "+91 98255 14007"
    digit_names = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9',
        'plus': '+'
    }
    
    # Match sequences like "nine eight two five five one four zero zero seven"
    # preceded/followed by word boundaries or parentheses
    def convert_digit_spelling(match):
        spell_str = match.group(0).lower()
        words = spell_str.split()
        digits = ''.join([digit_names.get(w, w) for w in words if w in digit_names])
        return digits
    
    # Pattern: word sequences of digit names with optional parentheses
    text = re.sub(
        r'(?:^|\s|\()((?:(?:zero|one|two|three|four|five|six|seven|eight|nine|plus)\s+)+(?:zero|one|two|three|four|five|six|seven|eight|nine))(?:\s|$|\))',
        lambda m: ' ' + convert_digit_spelling(m) + ' ',
        text,
        flags=re.IGNORECASE
    )
    
    # Convert explicit Indian number formats to words (lakh / crore).
    # ₹5,00,000 -> "one lakh", ₹33,40,504 -> "thirty three lakh forty thousand five hundred four"
    def indian_to_word(match):
        num_str = match.group(1).replace(",", "")
        num = int(num_str)
        # Helper lists
        units = ["zero","one","two","three","four","five","six","seven","eight","nine","ten",
                 "eleven","twelve","thirteen","fourteen","fifteen","sixteen","seventeen",
                 "eighteen","nineteen"]
        tens = ["","","twenty","thirty","forty","fifty","sixty","seventy","eighty","ninety"]
        def two_digit(n: int) -> str:
            if n < 20:
                return units[n]
            t = n // 10
            u = n % 10
            return tens[t] + ("" if u == 0 else " " + units[u])
        
        def recurse_words(n: int) -> str:
            if n < 100: return two_digit(n)
            return indian_to_word(re.match(r'(\d+)', str(n)))
            
        parts = []
        # Crore part (if any)
        if num >= 10000000:
            crore = num // 10000000
            parts.append(f"{recurse_words(crore)} crore")
            num %= 10000000
        # Lakh part (required for numbers >= 1,00,000)
        if num >= 100000:
            lakh = num // 100000
            parts.append(f"{recurse_words(lakh)} lakh")
            num %= 100000
        # Thousand part
        if num >= 1000:
            thousand = num // 1000
            parts.append(f"{recurse_words(thousand)} thousand")
            num %= 1000
        # Hundred part
        if num >= 100:
            hundred = num // 100
            parts.append(f"{units[hundred]} hundred")
            num %= 100
        # Remaining tens/units
        if num > 0:
            parts.append(two_digit(num))
        return " ".join(parts)
    # Handle shorthand Indian currency FIRST (e.g., ₹5L, ₹75K, ₹1.5L, ₹2Cr)
    # These come from LLM abbreviated output and must be expanded before TTS sees them
    text = re.sub(r"[₹$]\s*(\d+(?:\.\d+)?)\s*[Cc][Rr]\+?", lambda m: f"{m.group(1)} crore", text)
    text = re.sub(r"[₹$]\s*(\d+(?:\.\d+)?)\s*[Ll]\+?", lambda m: f"{m.group(1)} lakh", text)
    text = re.sub(r"[₹$]\s*(\d+(?:\.\d+)?)\s*[Kk]\+?", lambda m: f"{m.group(1)} thousand", text)

    # Matches all Indian number formats with commas: ₹75,000 / ₹1,00,000 / ₹1,00,00,000
    text = re.sub(r"[₹\$]\s*(\d{1,3}(?:,\d{2,3})+)", indian_to_word, text)

    # Replace shorthand price units
    text = re.sub(r"(\d+)\s*[lL]\b", r"\1 lakh", text)
    text = re.sub(r"(\d+)\s*[cC][rR]\b", r"\1 crore", text)

    # Convert inline numbered lists like "1. Bridal" or "2. Diamond" → newline + bullet
    # Works for both: inline "...right: 1. Bridal..." and newline-prefixed lists
    text = re.sub(r"(?<![\d.])\b(\d{1,2})[.)]\s+(?=[A-Z])", r"\n- ", text)

    # Replace price range dashes with "to"
    # Handles: "five lakh - one crore", "five lakh – ₹one crore", "five lakh–one crore+"
    text = re.sub(r"([a-z]+)\s*[-\u2013]+\s*[₹$]?([a-z\d])", r"\1 to \2", text, flags=re.IGNORECASE)
    # Spell out phone numbers digit‑by‑digit, preserving leading '+'
    def spell_number(match):
        number = match.group(0)
        digits = re.sub(r"[^0-9+]", "", number)
        digit_names_spell = {
            '0': 'zero', '1': 'one', '2': 'two', '3': 'three', '4': 'four',
            '5': 'five', '6': 'six', '7': 'seven', '8': 'eight', '9': 'nine'
        }
        parts = []
        for ch in digits:
            if ch == '+':
                parts.append("plus")
            elif ch in digit_names_spell:
                parts.append(digit_names_spell[ch])
            else:
                parts.append(ch)
        return " ".join(parts)
    text = re.sub(r"\+?\d[\d\s-]{5,}", spell_number, text)
    return text

def convert_digit_spellings_to_digits(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display.
    E.g., 'nine eight two five five one four zero zero seven' → '+91 98255 14007'
    """
    digit_map = {
        'zero': '0', 'one': '1', 'two': '2', 'three': '3', 'four': '4',
        'five': '5', 'six': '6', 'seven': '7', 'eight': '8', 'nine': '9'
    }
    
    def replace_spelled_sequence(match):
        spelled = match.group(0).lower()
        words = spelled.split()
        result = []
        for word in words:
            if word == 'plus':
                result.append('+')
            elif word in digit_map:
                result.append(digit_map[word])
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    # with optional "plus" prefix for phone numbers
    text = re.sub(
        r'(?:plus\s+)?(?:(?:zero|one|two|three|four|five|six|seven|eight|nine)\s+){4,}(?:zero|one|two|three|four|five|six|seven|eight|nine)',
        replace_spelled_sequence,
        text,
        flags=re.IGNORECASE
    )
    
    return text


logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api", tags=["Conversation"])

llm_provider = GroqLLMProvider()


def _uuid_or_none(raw) -> Optional[UUID]:
    if raw is None or raw == "":
        return None
    try:
        return UUID(str(raw))
    except ValueError:
        return None


import os

DEFAULT_SYSTEM_FALLBACK = (
    "You are a helpful English assistant. Keep answers concise and conversational. "
    "Do not use markdown or asterisks in replies meant to be spoken aloud."
)

try:
    _prompt_path = "Mirwah_Zara_Chatbot_Prompt.txt"
    if os.path.exists(_prompt_path):
        with open(_prompt_path, "r", encoding="utf-8") as _f:
            DEFAULT_SYSTEM_FALLBACK = _f.read().strip()
            logger.info("Loaded custom system prompt from %s", _prompt_path)
except Exception as _e:
    logger.error("Failed to load custom system prompt: %s", _e)



from routers import stt_router
from routers import tts_router


def retrieve_app_rag_results(user_text: str, *, use_rag: bool, top_k: int = 3) -> list[dict]:
    if not use_rag:
        return []
    try:
        provider = get_rag_provider()
        return provider.search(user_text, top_k=top_k)
    except Exception as e:
        logger.warning("RAG retrieval skipped: %s", e)
        return []


def format_rag_context(results: list[dict]) -> str:
    if not results:
        return ""
    return "\n\n---\n\n".join(r["content"] for r in results if r.get("content"))


def rag_sources(results: list[dict]) -> list[str]:
    sources = []
    for result in results:
        metadata = result.get("metadata") or {}
        source = metadata.get("source")
        if source and source not in sources:
            sources.append(source)
    return sources


def rag_references(results: list[dict]) -> list[dict]:
    refs = []
    for index, result in enumerate(results, 1):
        metadata = result.get("metadata") or {}
        content = (result.get("content") or "").strip()
        refs.append(
            {
                "index": index,
                "source": metadata.get("source") or "Knowledge base",
                "chunk_index": metadata.get("chunk_index"),
                "preview": content[:260],
            }
        )
    return refs

def load_app_config() -> dict:
    try:
        return _load_config()
    except Exception:
        return {}

def is_rag_classifier_enabled() -> bool:
    cfg = load_app_config()
    return bool(cfg.get("rag", {}).get("classifier", {}).get("enabled", False))


def log_rag_decision(
    *,
    user_text: str,
    use_rag: bool,
    llm_available: bool,
    classifier_enabled: bool,
    classifier_result: Optional[bool],
    effective_use_rag: bool,
) -> None:
    if not use_rag:
        reason = "client_disabled"
    elif not llm_available:
        reason = "llm_unavailable"
    elif not classifier_enabled:
        reason = "classifier_disabled"
    elif classifier_result is False:
        reason = "classifier_blocked"
    elif classifier_result is True:
        reason = "classifier_allowed"
    else:
        reason = "classifier_not_run"

    logger.info(
        "[RAG] decision requested=%s llm_available=%s classifier_enabled=%s "
        "classifier_result=%s final_enabled=%s reason=%s text=%r",
        use_rag,
        llm_available,
        classifier_enabled,
        classifier_result,
        effective_use_rag,
        reason,
        user_text.strip()[:120],
    )


def wav_duration_ms(audio_bytes: bytes) -> Optional[float]:
    try:
        with wave.open(io.BytesIO(audio_bytes), "rb") as wav_f:
            frames = wav_f.getnframes()
            sample_rate = wav_f.getframerate()
            if not sample_rate:
                return None
            return round((frames / float(sample_rate)) * 1000.0, 2)
    except Exception:
        return None


@router.websocket("/conversation")
async def websocket_conversation(websocket: WebSocket):
    """
    WebSocket: STT → LLM (multi-turn + optional RAG + rolling summary) → TTS.

    Client JSON:
      input_type: "text" | "audio"
      text, audio_b64
      output_type: "audio" | "text"
      conversation_id: optional UUID string
      assistant_profile_id: optional UUID string
      system_prompt: optional legacy override when no profile is used
      use_rag: optional bool — if false, skips retrieval even when profile has RAG enabled
    """
    await websocket.accept()

    stt_provider = stt_router._provider
    tts_provider = tts_router._provider
    db_enabled = getattr(websocket.app.state, "db_enabled", False)
    # Reuse one conversation per socket unless the client sends another id.
    sticky_conversation_id: Optional[UUID] = None
    abort_event = asyncio.Event()
    # Allows client to cancel or temporarily disable server-side TTS generation
    tts_cancel_event = asyncio.Event()
    # Current turn cancellation event.
    current_turn_task: Optional[asyncio.Task] = None
    current_turn_abort_event: Optional[asyncio.Event] = None
    # Keep a default output preference for this connection
    current_output_type = "audio"
    send_lock = asyncio.Lock()
    incoming: asyncio.Queue[Optional[dict]] = asyncio.Queue()

    async def safe_send_json(payload: dict) -> bool:
        if abort_event.is_set():
            return False
        try:
            async with send_lock:
                await websocket.send_json(payload)
            return True
        except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError) as e:
            abort_event.set()
            logger.info("Conversation websocket closed while sending JSON: %s", e)
            return False
        except Exception as e:
            abort_event.set()
            logger.warning("Conversation websocket send_json failed: %s", e)
            return False

    async def safe_send_bytes(data: bytes) -> bool:
        if abort_event.is_set():
            return False
        try:
            async with send_lock:
                await websocket.send_bytes(data)
            return True
        except (WebSocketDisconnect, RuntimeError, asyncio.CancelledError) as e:
            abort_event.set()
            logger.info("Conversation websocket closed while sending bytes: %s", e)
            return False
        except Exception as e:
            abort_event.set()
            logger.warning("Conversation websocket send_bytes failed: %s", e)
            return False

    async def receive_loop():
        while not abort_event.is_set():
            try:
                data = await websocket.receive_text()
            except WebSocketDisconnect:
                logger.info("Client disconnected from conversation websocket.")
                abort_event.set()
                await incoming.put(None)
                break
            try:
                payload = json.loads(data)
            except json.JSONDecodeError:
                if not await safe_send_json({"error": "Invalid JSON payload"}):
                    abort_event.set()
                    await incoming.put(None)
                    break
                continue
            await incoming.put(payload)

    async def handle_turn(payload: dict, turn_abort_event: asyncio.Event) -> None:
        nonlocal current_output_type, sticky_conversation_id
        input_type = payload.get("input_type", "text")
        output_type = payload.get("output_type", current_output_type or "audio")
        legacy_system = payload.get("system_prompt")
        if legacy_system:
            legacy_system = legacy_system.strip()
            if not legacy_system or legacy_system == "You are a helpful Hinglish assistant. Keep it brief.":
                legacy_system = None
        use_rag = payload.get("use_rag", True)
        llm_available = bool(llm_provider.is_available)
        classifier_enabled = is_rag_classifier_enabled()
        effective_use_rag = bool(use_rag) and llm_available
        rag_classifier_result: Optional[bool] = None
        request_started = time.perf_counter()

        conv_uuid = _uuid_or_none(payload.get("conversation_id")) or sticky_conversation_id
        profile_was_supplied = "assistant_profile_id" in payload
        profile_uuid = _uuid_or_none(payload.get("assistant_profile_id"))

        user_text = ""

        if input_type == "audio":
            audio_b64 = payload.get("audio_b64")
            if not audio_b64:
                if not await safe_send_json({"error": "Missing audio_b64 field"}):
                    return
                return
            try:
                audio_bytes = base64.b64decode(audio_b64)
                stt_started = time.perf_counter()
                stt_result = await asyncio.to_thread(stt_provider.transcribe, audio_bytes)
                print(
                    f"[LATENCY] stt_ms={(time.perf_counter() - stt_started) * 1000:.0f}"
                )
                user_text = stt_result.get("text", "")
                if not await safe_send_json({"type": "stt_result", "text": user_text}):
                    return
            except Exception as e:
                logger.error("STT Error: %s", e)
                if not await safe_send_json({"error": f"STT failed: {str(e)}"}):
                    return
                return
        else:
            user_text = payload.get("text", "")

        if not user_text.strip():
            if not await safe_send_json({"error": "Empty input text"}):
                return
            return

        if not current_output_type and payload.get("output_type"):
            current_output_type = payload.get("output_type")

        rag_classifier_task = None
        if effective_use_rag and classifier_enabled:
            rag_classifier_task = asyncio.create_task(
                llm_provider.classify_rag_intent(user_text)
            )

        turn_started = request_started
        first_text_sent = False
        first_audio_sent = False
        logger.info(
            f"[TURN] input_type={input_type} output_type={output_type} "
            f"use_rag={bool(use_rag)} text={user_text.strip()[:120]!r}"
        )
        token_acc: list[str] = []

        async def tee_llm(stream):
            async for t in stream:
                token_acc.append(t)
                yield t

        async def stream_segments(speech_stream, *, output_type: str, label: str):
            nonlocal first_text_sent, first_audio_sent
            segment_count = 0
            tts_queue = asyncio.Queue()

            async def tts_worker():
                nonlocal first_audio_sent
                while True:
                    item = await tts_queue.get()
                    if item is None:
                        tts_queue.task_done()
                        break
                    seg_id, seg_text, s_count = item
                    try:
                        if abort_event.is_set() or tts_cancel_event.is_set() or turn_abort_event.is_set():
                            continue
                        tts_started = time.perf_counter()
                        seg_text_for_tts = expand_abbreviations_for_tts(seg_text)
                        seg_text_for_tts = preprocess_text(seg_text_for_tts)
                        audio_bytes = await asyncio.to_thread(tts_provider.synthesize, seg_text_for_tts)
                        if not audio_bytes:
                            logger.warning("Skipping empty TTS audio for segment %s", seg_id)
                            continue
                        tts_latency_ms = round((time.perf_counter() - tts_started) * 1000, 2)
                        audio_duration_ms = wav_duration_ms(audio_bytes)
                        audio_gap_ms = (
                            round(tts_latency_ms - audio_duration_ms, 2)
                            if audio_duration_ms is not None
                            else None
                        )
                        logger.info(
                            "[LATENCY] tts_segment_ms=%.2f audio_ms=%s synth_minus_audio_ms=%s segment_id=%s chars=%d label=%s",
                            tts_latency_ms,
                            f"{audio_duration_ms:.2f}" if audio_duration_ms is not None else "unknown",
                            f"{audio_gap_ms:.2f}" if audio_gap_ms is not None else "unknown",
                            seg_id,
                            len(seg_text_for_tts),
                            label,
                        )

                        if not first_audio_sent:
                            first_audio_sent = True
                            logger.info(
                                "[LATENCY] first_tts_audio_ms=%.2f label=%s segment_id=%s",
                                (time.perf_counter() - turn_started) * 1000,
                                label,
                                seg_id,
                            )

                        if tts_cancel_event.is_set() or abort_event.is_set() or turn_abort_event.is_set():
                            continue
                        if not await safe_send_json(
                            {
                                "type": "audio_meta",
                                "segment_id": seg_id,
                                "mime_type": "audio/wav",
                            }
                        ):
                            abort_event.set()
                            continue
                        if not await safe_send_bytes(audio_bytes):
                            abort_event.set()
                            continue
                    except asyncio.CancelledError:
                        abort_event.set()
                        logger.info("TTS worker cancelled for segment %s", seg_id)
                        continue
                    except Exception as e:
                        logger.error("TTS error on segment %s: %r", seg_id, e)
                        if not await safe_send_json(
                            {
                                "type": "audio",
                                "segment_id": seg_id,
                                "audio_b64": None,
                                "error": str(e),
                            }
                        ):
                            abort_event.set()
                            continue
                    finally:
                        tts_queue.task_done()

            worker_task = None
            if output_type != "text":
                worker_task = asyncio.create_task(tts_worker())

            async def parse_follow_up(stream):
                is_follow_up = False
                async for chunk in stream:
                    if turn_abort_event.is_set() or abort_event.is_set():
                        break
                    if "<FOLLOW_UP>" in chunk:
                        is_follow_up = True
                        chunk = chunk.replace("<FOLLOW_UP>", "")

                    was_follow_up_before = is_follow_up

                    if "</FOLLOW_UP>" in chunk:
                        chunk = chunk.replace("</FOLLOW_UP>", "")
                        is_follow_up = False

                    if chunk.strip():
                        yield chunk, was_follow_up_before

            async for segment, is_seg_follow_up in parse_follow_up(speech_stream):
                if abort_event.is_set() or turn_abort_event.is_set():
                    break
                segment_count += 1
                segment_id = f"{int(turn_started * 1000)}-{segment_count}"
                if not first_text_sent:
                    first_text_sent = True

                segment_for_ui = convert_digit_spellings_to_digits_in_chunk(segment)
                segment_for_ui = expand_abbreviations_for_tts(segment_for_ui)

                if not await safe_send_json(
                    {
                        "type": "chunk",
                        "segment_id": segment_id,
                        "text": segment_for_ui,
                        "audio_b64": None,
                        "speech": output_type != "text",
                        "is_follow_up": is_seg_follow_up,
                    }
                ):
                    abort_event.set()
                    break

                if output_type != "text" and not turn_abort_event.is_set() and not abort_event.is_set():
                    await tts_queue.put((segment_id, segment, segment_count))

            if output_type != "text":
                await tts_queue.join()
                await tts_queue.put(None)
                await worker_task

        try:
            if db_enabled:
                async with async_session_maker() as session:
                    conv = await get_or_create_conversation(session, conv_uuid, profile_uuid)
                    if profile_was_supplied:
                        conv.assistant_profile_id = profile_uuid
                    elif conv.assistant_profile_id and not profile_uuid:
                        profile_uuid = conv.assistant_profile_id

                    profile = await get_profile(session, profile_uuid)

                    if rag_classifier_task is not None:
                        try:
                            rag_classifier_result = await rag_classifier_task
                        except Exception as e:
                            logger.warning("RAG classifier failed: %s", e)
                            rag_classifier_result = False
                        effective_use_rag = effective_use_rag and bool(rag_classifier_result)

                    log_rag_decision(
                        user_text=user_text,
                        use_rag=bool(use_rag),
                        llm_available=llm_available,
                        classifier_enabled=classifier_enabled,
                        classifier_result=rag_classifier_result,
                        effective_use_rag=effective_use_rag,
                    )

                    if use_rag and not effective_use_rag:
                        logger.warning(
                            "RAG requested but disabled by classifier or unavailable; skipping RAG retrieval."
                        )

                    rag_results = retrieve_app_rag_results(
                        user_text,
                        use_rag=effective_use_rag,
                    )
                    rag_context = format_rag_context(rag_results)

                    persona = profile.persona_text if profile else ""
                    company = profile.company_context_text if profile else ""
                    temperature = (
                        profile.llm_temperature if profile else 0.7
                    )

                    sys_prompt = build_system_prompt(
                        persona=persona or DEFAULT_SYSTEM_FALLBACK,
                        company=company,
                        rolling_summary=conv.rolling_summary or "",
                        rag_context=rag_context,
                        legacy_override=legacy_system,
                    )

                    seq_u = await next_seq(session, conv.id)
                    session.add(
                        Message(
                            conversation_id=conv.id,
                            role="user",
                            content=user_text.strip(),
                            seq=seq_u,
                        )
                    )
                    await session.flush()

                    recent = await load_recent_messages(session, conv)
                    messages = [{"role": "system", "content": sys_prompt}]
                    messages.extend(recent)
                    classifier_context = build_classification_context(recent)

                    if not await safe_send_json(
                        {
                            "type": "meta",
                            "conversation_id": str(conv.id),
                            "assistant_profile_id": str(profile.id)
                            if profile
                            else None,
                            "rag": {
                                "enabled": effective_use_rag,
                                "chunks": len(rag_results),
                                "sources": rag_sources(rag_results),
                                "references": rag_references(rag_results),
                            },
                        }
                    ):
                        return

                    logger.debug("System prompt length: %d", len(sys_prompt))
                    logger.debug("Recent messages count: %d", len(recent))
                    
                    if not sys_prompt.strip():
                        logger.error("System prompt is empty; aborting LLM call.")
                        if not await safe_send_json({"error": "Internal error: empty system prompt"}):
                            return
                        return
                    if not messages:
                        logger.error("Message list is empty; aborting LLM call.")
                        if not await safe_send_json({"error": "Internal error: empty messages for LLM"}):
                            return
                        return

                    classify_task = asyncio.create_task(
                        classify_interaction(
                            user_text.strip(),
                            llm_provider,
                            context=classifier_context,
                        )
                    )

                    raw_stream = llm_provider.generate_stream_messages(
                        messages, temperature=temperature
                    )
                    speech_stream = chunk_for_natural_speech(tee_llm(raw_stream))
                    await stream_segments(
                        speech_stream,
                        output_type=output_type,
                        label=f"conversation={conv.id}",
                    )

                    full_reply = "".join(token_acc).strip()
                    full_reply = convert_digit_spellings_to_digits(full_reply)
                    if not full_reply:
                        full_reply = "(empty response)"

                    seq_a = await next_seq(session, conv.id)
                    session.add(
                        Message(
                            conversation_id=conv.id,
                            role="assistant",
                            content=full_reply,
                            seq=seq_a,
                        )
                    )
                    await session.flush()

                    classification = await classify_task

                    analytics_log = await log_interaction(
                        session,
                        conv.id,
                        user_text.strip(),
                        full_reply,
                        classification=classification,
                    )
                    if analytics_log:
                        logger.debug(
                            f"[ANALYTICS] Classified: intent={analytics_log.intent_category}, "
                            f"is_complaint={analytics_log.is_complaint}, "
                            f"products={analytics_log.products_inquired}"
                        )

                    async def summarizer(previous_summary: str, transcript: str) -> str:
                        return await llm_provider.summarize_conversation(
                            previous_summary=previous_summary,
                            transcript=transcript,
                        )

                    await maybe_fold_summary(session, conv, summarizer)
                    await session.commit()
                    sticky_conversation_id = conv.id
            else:
                if rag_classifier_task is not None:
                    try:
                        rag_classifier_result = await rag_classifier_task
                    except Exception as e:
                        logger.warning("RAG classifier failed: %s", e)
                        rag_classifier_result = False
                    effective_use_rag = effective_use_rag and bool(rag_classifier_result)

                log_rag_decision(
                    user_text=user_text,
                    use_rag=bool(use_rag),
                    llm_available=llm_available,
                    classifier_enabled=classifier_enabled,
                    classifier_result=rag_classifier_result,
                    effective_use_rag=effective_use_rag,
                )

                if use_rag and not effective_use_rag:
                    logger.warning(
                        "RAG requested but disabled by classifier or unavailable; skipping RAG retrieval."
                    )

                rag_results = retrieve_app_rag_results(
                    user_text,
                    use_rag=effective_use_rag,
                )
                rag_context = format_rag_context(rag_results)
                system_prompt = build_system_prompt(
                    persona=DEFAULT_SYSTEM_FALLBACK,
                    company="",
                    rolling_summary="",
                    rag_context=rag_context,
                    legacy_override=legacy_system,
                )
                
                if not await safe_send_json(
                    {
                        "type": "meta",
                        "conversation_id": None,
                        "assistant_profile_id": None,
                        "rag": {
                            "enabled": effective_use_rag,
                            "chunks": len(rag_results),
                            "sources": rag_sources(rag_results),
                            "references": rag_references(rag_results),
                        },
                    }
                ):
                    return
                
                token_acc_stateless = []
                async def tee_llm_stateless(stream):
                    async for t in stream:
                        token_acc_stateless.append(t)
                        yield t
                
                raw_stream = llm_provider.generate_stream(system_prompt, user_text.strip())
                speech_stream = chunk_for_natural_speech(tee_llm_stateless(raw_stream))
                await stream_segments(
                    speech_stream,
                    output_type=output_type,
                    label="stateless",
                )
                
                full_reply_stateless = "".join(token_acc_stateless).strip()
                full_reply_stateless = convert_digit_spellings_to_digits(full_reply_stateless)
                
                print(
                    f"[LATENCY] stateless total_ms={(time.perf_counter() - turn_started) * 1000:.0f}"
                )

            if not await safe_send_json({"type": "done"}):
                return

        except Exception as e:
            if abort_event.is_set() or isinstance(e, WebSocketDisconnect):
                logger.info("Conversation websocket ended during pipeline execution.")
                return
            logger.exception("Pipeline error")
            if not await safe_send_json({"error": f"Pipeline failed: {str(e)}"}):
                return

    receiver_task = asyncio.create_task(receive_loop())
    try:
        while not abort_event.is_set():
            payload = await incoming.get()
            if payload is None:
                break

            if payload.get("type") == "control":
                action = payload.get("action")
                if action == "set_output":
                    out = payload.get("output_type")
                    if out == "text":
                        tts_cancel_event.set()
                    elif out == "audio":
                        tts_cancel_event.clear()
                    current_output_type = out or current_output_type
                    await safe_send_json({"type": "control_ack", "action": "set_output", "output_type": current_output_type})
                elif action == "cancel_tts":
                    tts_cancel_event.set()
                    await safe_send_json({"type": "audio_cancelled", "reason": "client_cancelled"})
                elif action == "synthesize_text":
                    synth_text = payload.get("text", "")
                    if synth_text:
                        async def _synth_and_send(txt: str):
                            try:
                                if abort_event.is_set() or tts_cancel_event.is_set():
                                    return
                                seg_id = f"synth-{int(time.time() * 1000)}"
                                seg_text_for_tts = preprocess_text(expand_abbreviations_for_tts(txt))
                                audio_bytes = await asyncio.to_thread(tts_provider.synthesize, seg_text_for_tts)
                                if not audio_bytes:
                                    await safe_send_json({"type": "audio_synthesize_failed", "error": "empty_audio"})
                                    return
                                if not await safe_send_json({"type": "audio_meta", "segment_id": seg_id, "mime_type": "audio/wav"}):
                                    return
                                await safe_send_bytes(audio_bytes)
                            except Exception as e:
                                logger.exception("Synthesize_text failed: %s", e)
                                await safe_send_json({"type": "audio_synthesize_failed", "error": str(e)})
                        asyncio.create_task(_synth_and_send(synth_text))
                    await safe_send_json({"type": "control_ack", "action": "synthesize_text"})
                continue

            if current_turn_task is not None and not current_turn_task.done():
                logger.info("Cancelling active turn before processing a new request.")
                tts_cancel_event.set()
                if current_turn_abort_event is not None:
                    current_turn_abort_event.set()
                current_turn_task.cancel()
                try:
                    await current_turn_task
                except asyncio.CancelledError:
                    pass
                current_turn_task = None
                current_turn_abort_event = None

            current_turn_abort_event = asyncio.Event()
            effective_output_type = payload.get("output_type", current_output_type or "audio")
            if effective_output_type == "audio":
                tts_cancel_event.clear()
            current_turn_task = asyncio.create_task(handle_turn(payload, current_turn_abort_event))
            try:
                await current_turn_task
            except asyncio.CancelledError:
                logger.info("Active turn task cancelled.")
            current_turn_task = None
            current_turn_abort_event = None
    except WebSocketDisconnect:
        logger.info("Client disconnected from conversation websocket.")
    finally:
        abort_event.set()
        if current_turn_task is not None and not current_turn_task.done():
            if current_turn_abort_event is not None:
                current_turn_abort_event.set()
            current_turn_task.cancel()
            try:
                await current_turn_task
            except asyncio.CancelledError:
                pass
        receiver_task.cancel()
        try:
            await receiver_task
        except asyncio.CancelledError:
            pass


@router.get("/conversations")
async def list_conversations(db: AsyncSession = Depends(get_session)):
    """List stored conversations."""
    res = await db.execute(
        select(Conversation)
        .options(selectinload(Conversation.messages))
        .order_by(Conversation.created_at.desc())
    )
    conversations = res.scalars().all()

    return [
        {
            "id": str(conv.id),
            "title": conv.title,
            "assistant_profile_id": str(conv.assistant_profile_id) if conv.assistant_profile_id else None,
            "created_at": conv.created_at.isoformat(),
            "updated_at": conv.updated_at.isoformat(),
            "message_count": len(conv.messages) if conv.messages is not None else None,
        }
        for conv in conversations
    ]


@router.get("/conversations/{conversation_id}/messages")
async def get_conversation_messages(
    conversation_id: UUID,
    db: AsyncSession = Depends(get_session),
):
    """Return conversation metadata + ordered chat history."""
    conv = await db.get(Conversation, conversation_id)
    if not conv:
        raise HTTPException(status_code=404, detail="Conversation not found")

    res = await db.execute(
        select(Message)
        .where(Message.conversation_id == conversation_id)
        .order_by(Message.seq)
    )
    messages = res.scalars().all()

    return {
        "conversation": {
            "id": str(conv.id),
            "title": conv.title,
            "assistant_profile_id": str(conv.assistant_profile_id) if conv.assistant_profile_id else None,
            "created_at": conv.created_at.isoformat(),
            "updated_at": conv.updated_at.isoformat(),
            "rolling_summary": conv.rolling_summary,
            "summary_upto_seq": conv.summary_upto_seq,
        },
        "messages": [
            {
                "id": str(msg.id),
                "role": msg.role,
                "content": msg.content,
                "seq": msg.seq,
                "created_at": msg.created_at.isoformat(),
            }
            for msg in messages
        ],
    }
