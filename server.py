"""FastAPI app: document library, chat sessions and the streaming chat endpoint."""
import json
import logging
import threading
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, Generator, List, Optional

from fastapi import FastAPI, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from langchain_core.documents import Document
from pydantic import BaseModel

import database as db
from config import BASE_DIR, GROQ_MODEL, UPLOAD_DIR, get_groq_key
from documents import find_document, list_documents, save_upload
from embeddings import file_hash, get_embedding_model, open_index
from llm import (
    GroqLLMClient,
    build_document_prompt,
    build_general_prompt,
    build_web_prompt,
    cited_numbers,
    format_context,
    is_not_found,
    normalize_citations,
)
from memory import contextualize_question, format_history, is_general_knowledge_request, pair_turns
from messages import DEFAULT_LANGUAGE, t, ui_language
from preprocessing import DocumentError
from retrieval import (
    DocumentIndex,
    build_document_index,
    chunks_of_page,
    hybrid_search,
    is_summary_request,
    requested_page,
    summary_chunks,
)
from utils import answer_language, needs_web_search, not_found_message, split_thinking, web_search

logger = logging.getLogger("rag.server")

STATIC_DIR = BASE_DIR / "static"
# doc_path the UI sends for a chat without a document.
GENERAL_MODE = "__GENEL_AI__"
# Stored in the database; the UI shows a translated label instead.
GENERAL_MODE_NAME = "Genel AI & Web Araması"

llm_client = GroqLLMClient(api_key=get_groq_key(), model_name=GROQ_MODEL)
_indexes: Dict[str, DocumentIndex] = {}  # by content hash


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Warm up in the background: the page opens at once, the first question waits less.
    threading.Thread(target=get_embedding_model, daemon=True).start()
    yield


# No CORS headers on purpose: only the page served from here may call the API.
app = FastAPI(title="Local Docs RAG Assistant", version="16.1", lifespan=lifespan)


class UILanguageMiddleware:
    """Make the UI language available to messages.t(), also while a response is streamed."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http":
            header = dict(scope["headers"]).get(b"x-ui-language", b"")
            ui_language.set(header.decode("latin-1") or DEFAULT_LANGUAGE)
        await self.app(scope, receive, send)


app.add_middleware(UILanguageMiddleware)
app.mount("/static", StaticFiles(directory=str(STATIC_DIR)), name="static")


class SessionRequest(BaseModel):
    doc_path: str
    model_name: Optional[str] = None
    title: Optional[str] = None


class ChatRequest(BaseModel):
    session_id: str
    question: str
    model_name: Optional[str] = None
    use_web_search: bool = False


def load_index(path: Path) -> DocumentIndex:
    key = file_hash(path)
    if key not in _indexes:
        _indexes[key] = build_document_index(open_index(path))
    return _indexes[key]


@app.get("/", include_in_schema=False)
def serve_index():
    # Always revalidate, so an updated UI is not hidden by the browser cache.
    return FileResponse(STATIC_DIR / "index.html", headers={"Cache-Control": "no-cache"})


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/models")
def get_models(refresh: bool = False):
    """Chat models that are live on Groq right now (cached; ?refresh=true asks again)."""
    llm_client.refresh_catalog(force=refresh)
    return {
        "models": llm_client.list_models(),
        "active_model": llm_client.default_model,
        "error": t(llm_client.catalog_error) if llm_client.catalog_error else None,
    }


@app.get("/api/documents")
def get_documents():
    return {"documents": list_documents()}


@app.post("/api/documents", status_code=201)
def upload_document(file: UploadFile):
    """Store and index an upload. Returns once the document is ready for questions."""
    path = None
    try:
        path = save_upload(file.filename or "", file.file)
        index = load_index(path)
    except DocumentError as e:
        if path is not None:
            path.unlink(missing_ok=True)  # unusable, do not keep it in the library
        raise HTTPException(status_code=422, detail=str(e))
    return {"name": path.name, "path": str(path), "folder": UPLOAD_DIR.name, "chunks": len(index.chunks)}


@app.get("/api/sessions")
def get_sessions():
    return {"sessions": db.list_sessions()}


@app.get("/api/sessions/{session_id}")
def get_session_details(session_id: str):
    session = db.get_session(session_id)
    if not session:
        raise HTTPException(status_code=404, detail=t("chat_not_found"))
    return {"session": session, "messages": db.get_messages(session_id)}


@app.post("/api/sessions")
def create_session(req: SessionRequest):
    session_id = uuid.uuid4().hex[:12]
    model_name = req.model_name or llm_client.default_model
    if req.doc_path == GENERAL_MODE:
        return db.create_session(session_id, req.title or GENERAL_MODE_NAME, GENERAL_MODE_NAME, model_name)

    path = find_document(path=req.doc_path)
    if path is None:
        raise HTTPException(status_code=404, detail=t("document_not_found"))
    return db.create_session(session_id, req.title or path.name, path.name, model_name, str(path))


@app.delete("/api/sessions/{session_id}")
def delete_session(session_id: str):
    db.delete_session(session_id)
    return {"status": "success"}


def source_info(number: int, chunk: Document, doc_name: str) -> Dict[str, Any]:
    page = chunk.metadata.get("page")
    return {
        "number": number,
        "source": doc_name,
        "page": page + 1 if isinstance(page, int) else None,
        "chunk": chunk.metadata.get("chunk"),
        "content": chunk.page_content,
    }


def select_chunks(index: DocumentIndex, question: str, search_question: str) -> List[Document]:
    """Chunks to answer from; empty if the document does not seem to cover the question."""
    page = requested_page(question)
    if page is not None:
        chunks = chunks_of_page(index.chunks, page)
        if chunks:
            return chunks
    if is_summary_request(question):
        return summary_chunks(index.chunks)
    chunks, relevant = hybrid_search(index, search_question)
    return chunks if relevant else []


def sse(event: Dict[str, Any]) -> str:
    return f"data: {json.dumps(event, ensure_ascii=False)}\n\n"


@app.post("/api/chat/stream")
def chat_stream(req: ChatRequest):
    session = db.get_session(req.session_id)
    if not session:
        raise HTTPException(status_code=404, detail=t("chat_not_found"))
    question = req.question.strip()
    if not question:
        raise HTTPException(status_code=422, detail=t("empty_question"))

    general_mode = session["doc_name"] == GENERAL_MODE_NAME
    index = None
    if not general_mode:
        path = find_document(session.get("doc_path"), session["doc_name"])
        if path is None:
            raise HTTPException(status_code=404, detail=t("document_gone", name=session["doc_name"]))
        try:
            index = load_index(path)
        except DocumentError as e:
            raise HTTPException(status_code=422, detail=str(e))

    model = req.model_name or session["model_name"] or llm_client.default_model
    db.update_session_model(req.session_id, model)

    past_messages = db.get_messages(req.session_id)
    turns = pair_turns(past_messages)
    history = format_history(turns)
    language = answer_language(question)
    db.add_message(req.session_id, "user", question)
    if not past_messages:
        db.update_session_title(req.session_id, question[:40])

    web_command = question.lower().startswith("/web ")
    wants_web = req.use_web_search or web_command or (general_mode and needs_web_search(question))

    prompts = None  # None: nothing relevant in the document, so the LLM is not asked
    sources: List[Dict[str, Any]] = []
    is_fallback = False  # answered from general knowledge although a document is open
    if wants_web:
        query = question[5:].strip() if web_command else question
        prompts = build_web_prompt(query, web_search(query), language, history)
    elif general_mode or is_general_knowledge_request(question):
        prompts = build_general_prompt(question, language, history)
        is_fallback = not general_mode
    else:
        chunks = select_chunks(index, question, contextualize_question(question, turns))
        if chunks:
            context, used = format_context(chunks)
            sources = [source_info(i, chunk, session["doc_name"]) for i, chunk in enumerate(used, 1)]
            prompts = build_document_prompt(
                question, context, session["doc_name"], language, history, summary=is_summary_request(question)
            )

    return StreamingResponse(
        stream_chat(req.session_id, question, model, prompts, sources, is_fallback),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


def stream_chat(
    session_id: str, question: str, model: str, prompts, sources: List[Dict[str, Any]], is_fallback: bool
) -> Generator[str, None, None]:
    """Server-sent events: meta, then text/reset/model_switched, then end (or error)."""
    yield sse({"type": "meta", "is_fallback": is_fallback, "model_name": model})

    if prompts is None:
        answer = not_found_message(question)
        db.add_message(session_id, "assistant", answer)
        yield sse({"type": "end", "answer": answer, "thinking": "", "context": [], "not_found": True})
        return

    raw = ""
    answered_by = model
    for event in llm_client.stream_answer(*prompts, model):
        if event["type"] == "done":
            answered_by = event["model"]
            continue
        if event["type"] == "text":
            raw += event["content"]
        elif event["type"] == "reset":
            raw = ""
        yield sse(event)
        if event["type"] == "error":
            return

    thinking, answer = split_thinking(raw)
    answer = normalize_citations(answer or raw.strip())
    not_found = is_not_found(answer)
    if not_found:
        answer = not_found_message(question)
        sources = []
    elif sources:
        # Show what the answer cites; if the model forgot to cite, everything it was given.
        cited = set(cited_numbers(answer))
        sources = [s for s in sources if s["number"] in cited] or sources

    db.add_message(session_id, "assistant", answer, sources, is_fallback)
    yield sse({
        "type": "end", "answer": answer, "thinking": thinking, "context": sources,
        "not_found": not_found, "model_name": answered_by,
    })
