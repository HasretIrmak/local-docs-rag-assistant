"""Central configuration for the RAG assistant.

Secrets and environment-specific settings come from environment variables,
optionally loaded from a local, git-ignored ``.env`` file (see ``.env.example``).
Nothing in this file is secret.
"""
import logging
import os
import sys
from pathlib import Path
from typing import List

from dotenv import load_dotenv

# Log lines may contain Turkish characters. When output is piped or redirected on
# Windows, the default code page (e.g. cp1254) cannot encode all of them and
# writing would crash the app.
for _stream in (sys.stdout, sys.stderr):
    if hasattr(_stream, "reconfigure"):
        _stream.reconfigure(encoding="utf-8", errors="replace")

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")  # real environment variables win


def _clean(value: str) -> str:
    return value.strip(" \"'\t\r\n")


def _env(name: str, default: str = "") -> str:
    return _clean(os.getenv(name, "")) or default


def _env_flag(name: str, default: bool) -> bool:
    return _env(name, "1" if default else "0").lower() in {"1", "true", "yes", "on"}


# --------------------------------------------------------------------------- #
# Application
# --------------------------------------------------------------------------- #
HOST = _env("RAG_HOST", "127.0.0.1")
PORT = int(_env("RAG_PORT", "8000"))
OPEN_BROWSER = _env_flag("RAG_OPEN_BROWSER", True)
DEBUG_MODE = _env_flag("RAG_DEBUG", False)

logging.basicConfig(level=logging.INFO, format="%(levelname)s [%(name)s] %(message)s")
logging.getLogger("rag").setLevel(logging.DEBUG if DEBUG_MODE else logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)

# --------------------------------------------------------------------------- #
# Storage
# --------------------------------------------------------------------------- #
DATA_DIR = Path(_env("RAG_DATA_DIR", str(BASE_DIR))).resolve()
DB_PATH = DATA_DIR / "chat_history.db"
CACHE_DIR = DATA_DIR / "vectordb_cache"
UPLOAD_DIR = DATA_DIR / "uploads"
DEMO_DIR = BASE_DIR / "demo"
MAX_UPLOAD_MB = int(_env("RAG_MAX_UPLOAD_MB", "100"))

# Opt-in: also list documents found in Desktop, Documents and Downloads.
SCAN_LOCAL_FOLDERS = _env_flag("RAG_SCAN_LOCAL_FOLDERS", False)


# --------------------------------------------------------------------------- #
# LLM
#
# Hosted model catalogs change often (models get deprecated and replaced), so
# nothing here is hard-wired: the UI lists the models that are live on Groq right
# now, and a retired model is replaced automatically (see llm.py). Override the
# primary model and the fallback order with RAG_GROQ_MODEL / RAG_FALLBACK_MODELS
# (comma-separated) in your .env.
# See Groq's list of active models: https://console.groq.com/docs/models
# --------------------------------------------------------------------------- #
def get_groq_key() -> str:
    """Return the Groq API key, re-reading .env so a key added later is picked up."""
    load_dotenv(BASE_DIR / ".env")
    return _env("GROQ_API_KEY")


GROQ_MODEL = _env("RAG_GROQ_MODEL", "qwen/qwen3.8-27b")
FALLBACK_MODELS: List[str] = [
    m for m in map(_clean, os.getenv("RAG_FALLBACK_MODELS", "openai/gpt-oss-120b,openai/gpt-oss-20b").split(",")) if m
]
# Primary model first, then fallbacks, without duplicates.
MODEL_CHAIN = list(dict.fromkeys([GROQ_MODEL] + FALLBACK_MODELS))

# Optional friendly labels; badge and desc are keys in messages.py. Models without an
# entry are described from the live metadata Groq returns, so new models need no code change.
MODEL_DESCRIPTIONS = {
    "qwen/qwen3.8-27b": {
        "name": "Qwen 3.8 27B",
        "badge": "badge_multilingual",
        "desc": "desc_multilingual"
    },
    "openai/gpt-oss-120b": {
        "name": "OpenAI GPT-OSS 120B",
        "badge": "badge_reasoning",
        "desc": "desc_reasoning"
    },
    "openai/gpt-oss-20b": {
        "name": "OpenAI GPT-OSS 20B",
        "badge": "badge_fast",
        "desc": "desc_fast"
    },
}

# How long the live model list is cached before Groq is asked again.
MODEL_CATALOG_TTL_SECONDS = 600
# Models with a smaller context window cannot fit the prompt plus the answer.
MIN_MODEL_CONTEXT = 8192
MAX_ANSWER_TOKENS = 4096
LLM_TIMEOUT_SECONDS = 60
STOP_WORDS = ["<|im_end|>"]

# Free Groq plans allow about 8K tokens per minute and model, and the answer budget
# counts towards that, so the prompt has to stay small.
MAX_CONTEXT_CHARS = 7000
MAX_QUESTION_CHARS = 4000

# --------------------------------------------------------------------------- #
# Documents and retrieval
# --------------------------------------------------------------------------- #
EMBEDDING_MODEL = "intfloat/multilingual-e5-small"
# E5 models are trained with these prefixes.
QUERY_PREFIX = "query: "
PASSAGE_PREFIX = "passage: "
BATCH_SIZE = 32

# Language of scanned pages: a Windows OCR language pack, or Tesseract data on Linux.
OCR_LANGUAGE = _env("RAG_OCR_LANGUAGE", "tr")

CHUNK_SIZE = 800
CHUNK_OVERLAP = 150

SEMANTIC_TOP_K = 10
FINAL_TOP_K = 5
SEMANTIC_WEIGHT = 0.65
KEYWORD_WEIGHT = 0.35

# Minimum cosine similarity of the best chunk. Below it the question is treated as
# unrelated to the document and no LLM call is made. E5 scores are compressed: in our
# measurements relevant questions scored 0.75-0.92 (lowest when the question and the
# document are in different languages) and unrelated ones 0.71-0.82. The ranges overlap,
# so this only filters clear misses; the prompt handles the rest.
RELEVANCE_THRESHOLD = float(_env("RAG_RELEVANCE_THRESHOLD", "0.73"))

SEARXNG_URLS = [
    _env("SEARXNG_URL", "https://searx.be"),
    "https://searx.space",
    "https://searx.fyi",
    "https://searx.si",
]

# --------------------------------------------------------------------------- #
# Intent triggers (matched against the lower-cased question)
# --------------------------------------------------------------------------- #
GENERAL_KNOWLEDGE_TRIGGERS = [
    "kendi bilginle", "genel bilginle", "genel kültürünle", "dış bilgi",
    "belgede olmasa da", "bağlam dışı", "belgeden bağımsız", "belge dışı",
    "your own knowledge", "general knowledge", "outside the document",
]

SUMMARY_TRIGGERS = [
    "özetle", "ozetle", "özeti", "ozeti", "özet çıkar", "konusu ne", "genel olarak ne",
    "summarize", "summarise", "summary", "overview",
    "what is this document about", "what is this about", "what is the document about",
]

AUTO_WEB_TRIGGERS = [
    "en son", "güncel", "son haber", "en yeni", "fiyatı", "bugün", "kaç tl",
    "kim kazandı", "son durum", "yeni çıkan", "hava durumu", "dolar kaç", "euro kaç", "borsa",
    "latest", "today", "current price", "weather",
]

ORDINALS = {
    "ilk": 1, "birinci": 1, "ikinci": 2, "üçüncü": 3, "dördüncü": 4, "beşinci": 5,
    "altıncı": 6, "yedinci": 7, "sekizinci": 8, "dokuzuncu": 9, "onuncu": 10,
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5,
}

ENGLISH_INDICATORS = {
    "the", "is", "are", "were", "what", "who", "when", "where", "why", "how", "which", "does", "did", "do",
    "of", "and", "this", "summarize", "summarise", "explain", "list", "tell", "can", "describe",
}

TURKISH_INDICATORS = {
    "nedir", "ne", "açıkla", "özetle", "detaylı", "nasıl", "neden", "mı", "mi", "mu", "mü",
    "acikla", "ozetle", "nelerdir", "kaç", "kac", "hangi", "var", "yok", "içeriği", "hakkında",
    "bu", "ve", "kim", "kimdir", "nerede", "bana", "belgede", "kitapta", "anlat", "nasil",
}
