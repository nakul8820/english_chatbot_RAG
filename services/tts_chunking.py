"""
Buffer streamed LLM tokens into sentence-sized speech segments.

Shorter clips reduce first-audio latency for slower TTS models like Chatterbox.
"""

from __future__ import annotations

import re
import logging
from collections.abc import AsyncIterator
from typing import Optional, Tuple

logger = logging.getLogger(__name__)


MIN_SEGMENT_CHARS = 1
MAX_SEGMENT_CHARS = 150
SOFT_COMMA_AFTER = 80

_STRONG = re.compile(r"[.?!।]+(?:\s+|$)")
_SOFT = re.compile(r"[,;:]\s+")
_COMMON_ABBREVIATIONS = {
    "dr.",
    "mr.",
    "mrs.",
    "ms.",
    "prof.",
    "sr.",
    "jr.",
    "st.",
    "vs.",
    "etc.",
    "e.g.",
    "i.e.",
    "opp.",
    "co.",
    "pvt.",
    "ltd.",
}

# Abbreviation expansions for TTS
_ABBREVIATION_EXPANSIONS = {
    "opp.": "Opposite",
    "dr.": "Doctor",
    "mr.": "Mister",
    "mrs.": "Missus",
    "ms.": "Miss",
    "prof.": "Professor",
    "sr.": "Senior",
    "jr.": "Junior",
    "st.": "Saint",
    "vs.": "versus",
    "co.": "Company",
    "pvt.": "Private",
    "ltd.": "Limited",
}


def _clean_spoken_text(text: str) -> str:
    t = text.replace("**", "").replace("*", "")
    t = re.sub(r"(?m)^\s*[-*]\s+", "", t)
    # Replace horizontal whitespace with a single space, but preserve newlines
    return re.sub(r"[^\S\n]+", " ", t).strip(" \t")


def _split_hard(buffer: str) -> tuple[str, str] | None:
    """Split at last space before MAX_SEGMENT_CHARS."""
    if len(buffer) <= MAX_SEGMENT_CHARS:
        return None
    cut = buffer.rfind(" ", MIN_SEGMENT_CHARS, MAX_SEGMENT_CHARS)
    if cut <= MIN_SEGMENT_CHARS:
        cut = MAX_SEGMENT_CHARS
    left = buffer[:cut].strip(" \t")
    right = buffer[cut:].lstrip(" \t")
    if left:
        return left, right
    return None


def _ends_with_abbreviation(text: str) -> bool:
    last = text.strip(" \t").split(" ")[-1].lower()
    if last in _COMMON_ABBREVIATIONS:
        return True
    # Don't split on numbered list markers like "1.", "2.", "10."
    if re.match(r"^\d{1,2}\.$", last):
        return True
    return False


def _split_at_bullet_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split after a complete bullet item if buffer contains multiple bullets OR after last bullet before sentence.
    E.g., "• Store: X\n• Email: Y\n\nIf you..." → ("• Store: X\n• Email: Y", "If you...")
    This keeps bullet items intact for better chunking.
    """
    # Pattern: match bullet items including the last one if followed by regular text or another bullet
    # Matches: \n• [content] followed by either another \n• OR \n[non-bullet text]
    bullet_pattern = r"\n[•\-]\s+[^\n]+(?=\n(?:[•\-]\s+|[A-Z]))"
    match = re.search(bullet_pattern, buffer)
    if match:
        end_pos = match.end()
        left = buffer[:end_pos].strip(" \t")
        right = buffer[end_pos:].lstrip(" \t\n")
        if left and right:
            return left, right
    return None


def _split_at_newline_boundary(buffer: str) -> tuple[str, str] | None:
    """
    Split at natural paragraph/line boundaries when content is substantial.
    Good for breaking between sections without splitting mid-sentence.
    """
    # Look for double newline (paragraph break) or single newline after a complete thought
    double_newline = buffer.find("\n\n")
    if double_newline > 0 and double_newline >= MIN_SEGMENT_CHARS and double_newline <= MAX_SEGMENT_CHARS:
        left = buffer[:double_newline].strip(" \t")
        right = buffer[double_newline:].lstrip(" \t\n")
        if left and right:
            return left, right
    
    # For single newlines in bullet lists or structured content
    if len(buffer) > MAX_SEGMENT_CHARS * 1.2:  # Only if significantly over limit
        single_newline = buffer.rfind("\n", MIN_SEGMENT_CHARS, MAX_SEGMENT_CHARS)
        if single_newline > 0:
            left = buffer[:single_newline].strip(" \t")
            right = buffer[single_newline:].lstrip(" \t\n")
            if left and right:
                return left, right
    
    return None


def _next_segment(buffer: str, stream_done: bool) -> Optional[Tuple[str, str]]:
    """
    Return (segment_to_speak, new_buffer) or None if more tokens should arrive first.
    Priority order:
    1. Bullet list boundaries (keep items together)
    2. Strong punctuation (sentence endings)
    3. Newline boundaries (paragraph/section breaks)
    4. Hard limit (character count)
    5. Soft punctuation (commas)
    """
    if not buffer.strip(" \t"):
        return None

    # 1. Try bullet boundary first - keeps contact info/lists together
    bullet = _split_at_bullet_boundary(buffer)
    if bullet:
        result = (_clean_spoken_text(bullet[0]), bullet[1])
        logger.debug(f"_next_segment: BULLET BOUNDARY - yielding {len(result[0])} chars, {len(result[1])} chars remain")
        return result

    # 2. Strong punctuation: first sentence boundary
    best_end = None
    for m in _STRONG.finditer(buffer):
        if _ends_with_abbreviation(buffer[:m.start() + 1]):
            continue
        if m.end() >= MIN_SEGMENT_CHARS:
            best_end = m.end()
            break
    if best_end is not None:
        seg = buffer[:best_end].strip(" \t")
        rest = buffer[best_end:]
        if seg:
            result = (_clean_spoken_text(seg), rest)
            logger.debug(f"_next_segment: STRONG PUNCT - yielding {len(result[0])} chars, {len(result[1])} chars remain")
            return result

    # 3. Try newline boundaries (for structured content)
    newline = _split_at_newline_boundary(buffer)
    if newline:
        result = (_clean_spoken_text(newline[0]), newline[1])
        logger.debug(f"_next_segment: NEWLINE BOUNDARY - yielding {len(result[0])} chars, {len(result[1])} chars remain")
        return result

    # 4. Hard split: max character limit
    hard = _split_hard(buffer)
    if hard:
        result = (_clean_spoken_text(hard[0]), hard[1])
        logger.debug(f"_next_segment: HARD SPLIT - yielding {len(result[0])} chars, {len(result[1])} chars remain")
        return result

    # 5. Soft comma / semicolon only when already fairly long
    if len(buffer) >= SOFT_COMMA_AFTER:
        best = -1
        for m in _SOFT.finditer(buffer):
            if m.end() >= MIN_SEGMENT_CHARS:
                best = max(best, m.end())
        if best > 0:
            seg = buffer[:best].strip(" \t")
            rest = buffer[best:]
            if seg:
                result = (_clean_spoken_text(seg), rest)
                logger.debug(f"_next_segment: SOFT PUNCT - yielding {len(result[0])} chars, {len(result[1])} chars remain")
                return result

    if stream_done and buffer.strip(" \t"):
        result = (_clean_spoken_text(buffer.strip(" \t")), "")
        logger.debug(f"_next_segment: STREAM DONE - yielding final {len(result[0])} chars")
        return result

    return None


async def chunk_for_natural_speech(
    token_stream: AsyncIterator[str],
) -> AsyncIterator[str]:
    buffer = ""
    chunk_id = 0
    async for piece in token_stream:
        buffer += piece
        while True:
            taken = _next_segment(buffer, stream_done=False)
            if not taken:
                break
            chunk, buffer = taken
            if chunk:
                chunk_id += 1
                logger.debug(f"[YIELD {chunk_id}] {chunk[:60]}")
                yield chunk

    while buffer.strip(" \t"):
        taken = _next_segment(buffer, stream_done=True)
        if not taken:
            break
        chunk, buffer = taken
        if chunk:
            chunk_id += 1
            logger.debug(f"[YIELD {chunk_id}] (final) {chunk[:60]}")
            yield chunk


def expand_abbreviations_for_tts(text: str) -> str:
    """Expand common abbreviations for TTS pronunciation.
    E.g., "Opp." → "Opposite", "Dr." → "Doctor"
    Only applies to chunks going to TTS, not to UI display.
    """
    result = text
    for abbrev, expansion in _ABBREVIATION_EXPANSIONS.items():
        # Use negative lookahead (?!\w) instead of \b to handle periods correctly
        # E.g., "Opp." has no word boundary after period, so \b fails; (?!\w) works
        pattern = re.escape(abbrev) + r'(?!\w)'
        result = re.sub(pattern, expansion, result, flags=re.IGNORECASE)
    return result


def convert_digit_spellings_to_digits_in_chunk(text: str) -> str:
    """Convert spelled-out digits back to actual digits for UI display per-chunk.
    E.g., 'nine eight two five five' → '98255' (NO SPACES between digits)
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
        # Return digits as continuous string with NO spaces
        return ''.join(result)
    
    # Match sequences of digit words (at least 5 words to avoid false positives)
    text = re.sub(
        r'(?:plus\s+)?(?:(?:zero|one|two|three|four|five|six|seven|eight|nine)\s+){4,}(?:zero|one|two|three|four|five|six|seven|eight|nine)',
        replace_spelled_sequence,
        text,
        flags=re.IGNORECASE
    )
    
    return text
