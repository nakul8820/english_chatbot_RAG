"""
Optional RAG: chunk text, embed with sentence-transformers, retrieve by cosine similarity.

If sentence_transformers is unavailable or nothing is indexed, retrieval returns "".
"""

from __future__ import annotations

import json
import logging
import re
from typing import TYPE_CHECKING, Optional, Union, List

import numpy as np
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models import AssistantProfile, RagChunk, RagDocument

if TYPE_CHECKING:
    pass

logger = logging.getLogger(__name__)

_EMBED_MODEL = None
_CHUNK_CHARS = 900
_CHUNK_OVERLAP = 120
_TOP_K = 4


def _get_embed_model():
    global _EMBED_MODEL
    if _EMBED_MODEL is not None:
        return _EMBED_MODEL
    try:
        from sentence_transformers import SentenceTransformer

        _EMBED_MODEL = SentenceTransformer("sentence-transformers/all-MiniLM-L6-v2")
    except Exception as e:
        logger.warning("RAG embeddings unavailable (%s). Install sentence-transformers.", e)
        _EMBED_MODEL = False
    return _EMBED_MODEL


def _embed_text(text: str) -> Optional[np.ndarray]:
    model = _get_embed_model()
    if model is False or model is None:
        return None
    v = model.encode(text, normalize_embeddings=True)
    return np.asarray(v, dtype=np.float32)


def _cosine(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.dot(a, b))


def _chunk_plaintext(body: str) -> list[str]:
    body = body.strip()
    if not body:
        return []
    parts = re.split(r"\n\s*\n+", body)
    chunks: list[str] = []
    buf = ""
    for p in parts:
        p = p.strip()
        if not p:
            continue
        if len(buf) + len(p) + 1 <= _CHUNK_CHARS:
            buf = f"{buf}\n\n{p}".strip() if buf else p
            continue
        if buf:
            chunks.append(buf)
        while len(p) > _CHUNK_CHARS:
            chunks.append(p[:_CHUNK_CHARS])
            p = p[_CHUNK_CHARS - _CHUNK_OVERLAP :]
        buf = p
    if buf:
        chunks.append(buf)
    return chunks


async def index_text_document(
    session: AsyncSession,
    profile_id,
    title: str,
    body: str,
) -> Optional[RagDocument]:
    chunks_text = _chunk_plaintext(body)
    if not chunks_text:
        return None

    doc = RagDocument(assistant_profile_id=profile_id, title=title or "Untitled")
    session.add(doc)
    await session.flush()

    model = _get_embed_model()
    for i, chunk in enumerate(chunks_text):
        emb_json = None
        if model is not False and model is not None:
            vec = _embed_text(chunk)
            if vec is not None:
                emb_json = json.dumps(vec.tolist())
        rc = RagChunk(
            document_id=doc.id,
            chunk_index=i,
            content=chunk,
            embedding_json=emb_json,
        )
        session.add(rc)

    await session.flush()
    await session.refresh(doc)
    return doc


async def retrieve_context(
    session: AsyncSession,
    profile: Optional[AssistantProfile],
    user_query: str,
    top_k: int = _TOP_K,
) -> str:
    if not profile or not profile.rag_enabled:
        return ""

    qvec = _embed_text(user_query.strip())
    scored: list[tuple[float, str]] = []

    q = (
        select(RagChunk, RagDocument)
        .join(RagDocument, RagChunk.document_id == RagDocument.id)
        .where(RagDocument.assistant_profile_id == profile.id)
    )
    res = await session.execute(q)
    rows = res.all()

    if qvec is not None:
        for chunk, _doc in rows:
            if not chunk.embedding_json:
                continue
            try:
                cvec = np.asarray(json.loads(chunk.embedding_json), dtype=np.float32)
                score = _cosine(qvec, cvec)
                scored.append((score, chunk.content))
            except (json.JSONDecodeError, ValueError):
                continue
        scored.sort(key=lambda x: x[0], reverse=True)
    else:
        # Lightweight fallback: token overlap when embeddings missing
        q_tokens = set(re.findall(r"\w+", user_query.lower()))
        for chunk, _doc in rows:
            ct = set(re.findall(r"\w+", chunk.content.lower()))
            if not q_tokens:
                overlap = 0.0
            else:
                overlap = len(q_tokens & ct) / max(1, len(q_tokens))
            scored.append((overlap, chunk.content))
        scored.sort(key=lambda x: x[0], reverse=True)

    seen = set()
    out: list[str] = []
    for _s, text in scored[: max(top_k * 3, top_k)]:
        t = text.strip()
        if not t or t in seen:
            continue
        seen.add(t)
        out.append(t)
        if len(out) >= top_k:
            break

    if not out:
        return ""

    return "\n\n---\n\n".join(out)
