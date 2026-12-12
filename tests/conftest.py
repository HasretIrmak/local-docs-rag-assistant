"""Tests run offline: no Groq calls, no embedding model download, no user data."""
import hashlib
import os
import re
import sys
import tempfile
from pathlib import Path

# Must be set before config is imported. An existing variable wins over .env.
os.environ["GROQ_API_KEY"] = ""
os.environ["RAG_DATA_DIR"] = tempfile.mkdtemp(prefix="rag-tests-")
os.environ["RAG_SCAN_LOCAL_FOLDERS"] = "0"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from langchain_core.embeddings import Embeddings  # noqa: E402


class WordHashEmbeddings(Embeddings):
    """Bag-of-words vectors: texts are similar exactly when they share words."""

    def _embed(self, text):
        vector = [0.0] * 512
        for word in set(re.findall(r"\w+", text.lower())):
            vector[int(hashlib.md5(word.encode()).hexdigest(), 16) % 512] = 1.0
        norm = sum(v * v for v in vector) ** 0.5 or 1.0
        return [v / norm for v in vector]

    def embed_documents(self, texts):
        return [self._embed(t) for t in texts]

    def embed_query(self, text):
        return self._embed(text)


@pytest.fixture(autouse=True)
def isolated_app(monkeypatch, tmp_path):
    import embeddings
    import retrieval
    import server
    model = WordHashEmbeddings()
    monkeypatch.setattr(embeddings, "CACHE_DIR", tmp_path / "cache")
    monkeypatch.setattr(server, "_indexes", {})
    monkeypatch.setattr(embeddings, "get_embedding_model", lambda: model)
    monkeypatch.setattr(server, "get_embedding_model", lambda: model)
    # The real threshold is calibrated for E5 scores, not for these vectors.
    monkeypatch.setattr(retrieval, "RELEVANCE_THRESHOLD", 0.2)


@pytest.fixture
def handbook(tmp_path):
    """A DOCX with three clearly separate topics, long enough to be split into chunks."""
    from docx import Document
    filler = "General remarks follow without any particular detail. " * 12
    doc = Document()
    doc.add_paragraph("The warranty period of the Filiz robot is 38 months. " + filler)
    doc.add_paragraph("Employees receive 23 vacation days after three years. " + filler)
    doc.add_paragraph("Support answers critical incidents within 95 minutes. " + filler)
    path = tmp_path / "handbook.docx"
    doc.save(path)
    return path
