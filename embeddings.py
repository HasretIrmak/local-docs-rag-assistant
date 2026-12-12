"""Embedding model and the per-document vector index (Chroma, cached on disk)."""
import hashlib
import logging
import shutil
import threading
from pathlib import Path

from langchain_chroma import Chroma

from config import BATCH_SIZE, CACHE_DIR, EMBEDDING_MODEL, PASSAGE_PREFIX, QUERY_PREFIX
from preprocessing import DocumentError, load_document, split_documents

logger = logging.getLogger("rag.embeddings")

# Part of the cache key: bump it when extraction, chunking or embedding changes.
INDEX_VERSION = "v2"

_model = None
_model_lock = threading.Lock()
# Two requests must not index the same file at once, and PDFium is not thread-safe.
_index_lock = threading.Lock()


def get_embedding_model():
    """Load the model on first use, so importing this module stays cheap."""
    global _model
    with _model_lock:
        if _model is None:
            import torch
            from langchain_huggingface import HuggingFaceEmbeddings

            device = "cuda" if torch.cuda.is_available() else "cpu"
            logger.info("Loading embedding model %s on %s", EMBEDDING_MODEL, device)
            _model = HuggingFaceEmbeddings(
                model_name=EMBEDDING_MODEL,
                model_kwargs={"device": device},
                encode_kwargs={"normalize_embeddings": True, "prompt": PASSAGE_PREFIX},
                query_encode_kwargs={"normalize_embeddings": True, "prompt": QUERY_PREFIX},
            )
            logger.info("Embedding model ready")
        return _model


def file_hash(path: Path) -> str:
    with open(path, "rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def open_index(path: Path) -> Chroma:
    """Open the cached index of a document, building it first if needed.

    Raises DocumentError if the document cannot be indexed.
    """
    with _index_lock:
        return _open_or_build_index(path)


def _open_or_build_index(path: Path) -> Chroma:
    cache_dir = CACHE_DIR / f"{INDEX_VERSION}_{file_hash(path)[:24]}"
    # Present only while indexing. If it is still here, the app was closed halfway
    # and the cache covers just part of the document.
    building = cache_dir.with_name(cache_dir.name + ".building")
    if building.exists():
        shutil.rmtree(cache_dir, ignore_errors=True)

    def open_store() -> Chroma:
        return Chroma(
            persist_directory=str(cache_dir),
            embedding_function=get_embedding_model(),
            collection_metadata={"hnsw:space": "cosine"},
        )

    if cache_dir.exists():
        return open_store()

    chunks = split_documents(load_document(path))
    logger.info("Indexing %s (%d chunks)", path.name, len(chunks))
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    building.touch()
    try:
        store = open_store()
        for i in range(0, len(chunks), BATCH_SIZE):
            store.add_documents(chunks[i:i + BATCH_SIZE])
    except Exception as e:
        logger.exception("Indexing %s failed", path.name)
        raise DocumentError("Belge indekslenemedi. Ayrıntılar sunucu günlüğünde.") from e
    building.unlink()
    logger.info("Indexed %s", path.name)
    return store
