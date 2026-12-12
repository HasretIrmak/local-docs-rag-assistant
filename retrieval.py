"""Hybrid retrieval (semantic + BM25) and question intent detection."""
import re
from dataclasses import dataclass
from typing import List, Optional, Tuple

from langchain_chroma import Chroma
from langchain_core.documents import Document
from rank_bm25 import BM25Okapi

from config import (
    FINAL_TOP_K,
    KEYWORD_WEIGHT,
    ORDINALS,
    RELEVANCE_THRESHOLD,
    SEMANTIC_TOP_K,
    SEMANTIC_WEIGHT,
    SUMMARY_TRIGGERS,
)


def tokenize(text: str) -> List[str]:
    return re.findall(r"\w+", text.lower())


@dataclass
class DocumentIndex:
    """Everything needed to search one document."""
    store: Chroma
    chunks: List[Document]  # in document order
    bm25: BM25Okapi


def build_document_index(store: Chroma) -> DocumentIndex:
    data = store.get()
    chunks = [
        Document(id=chunk_id, page_content=text, metadata=metadata or {})
        for chunk_id, text, metadata in zip(data["ids"], data["documents"], data["metadatas"])
    ]
    chunks.sort(key=lambda c: c.metadata.get("chunk", 0))
    return DocumentIndex(store, chunks, BM25Okapi([tokenize(c.page_content) or [""] for c in chunks]))


def hybrid_search(index: DocumentIndex, question: str) -> Tuple[List[Document], bool]:
    """Return the best chunks and whether the document seems to cover the question."""
    if not question.strip():
        return [], False

    semantic = {
        doc.id: 1.0 - distance  # cosine distance -> cosine similarity
        for doc, distance in index.store.similarity_search_with_score(question, k=SEMANTIC_TOP_K)
    }
    # BM25 goes negative in very short documents; that must not cancel a semantic match.
    keyword = [max(0.0, float(s)) for s in index.bm25.get_scores(tokenize(question))]
    best_keyword = max(keyword, default=0.0) or 1.0

    ranked = sorted(
        (
            (SEMANTIC_WEIGHT * semantic.get(chunk.id, 0.0) + KEYWORD_WEIGHT * score / best_keyword, i, chunk)
            for i, (chunk, score) in enumerate(zip(index.chunks, keyword))
            if chunk.id in semantic or score > 0
        ),
        key=lambda item: (-item[0], item[1]),
    )
    # Only the semantic score is absolute. The keyword score is relative to the best
    # chunk, so something always gets full marks, even for an unrelated question.
    relevant = max(semantic.values(), default=0.0) >= RELEVANCE_THRESHOLD
    return [chunk for _, _, chunk in ranked[:FINAL_TOP_K]], relevant


def requested_page(question: str) -> Optional[int]:
    """Page number the question asks for, e.g. "3. sayfa", "page 3", "ilk sayfa"."""
    text = question.lower()
    match = re.search(r"\b(\d+)\s*\.?\s*sayfa(?!l)|\b(?:sayfa|page|slide|slayt)\s+(\d+)\b", text)
    if match:
        return int(match.group(1) or match.group(2))
    match = re.search(rf"\b({'|'.join(ORDINALS)})\s+(?:sayfa|page|slide|slayt)", text)
    return ORDINALS[match.group(1)] if match else None


def chunks_of_page(chunks: List[Document], page_number: int) -> List[Document]:
    return [c for c in chunks if c.metadata.get("page") == page_number - 1]


def is_summary_request(question: str) -> bool:
    text = question.lower()
    return any(trigger in text for trigger in SUMMARY_TRIGGERS)


def summary_chunks(chunks: List[Document], limit: int = 8) -> List[Document]:
    """The opening chunks (title, contents) plus an even sample of the rest."""
    if len(chunks) <= limit:
        return chunks
    opening = limit // 2
    rest = limit - opening
    step = (len(chunks) - opening) / rest
    return chunks[:opening] + [chunks[opening + int(step * i + step / 2)] for i in range(rest)]
