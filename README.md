# Local Docs RAG Assistant

**English** | [Türkçe](README.tr.md)

Upload a PDF, Word or PowerPoint file and ask questions about it. Every answer cites the page it came from, and when the document does not contain the answer, the assistant says so instead of guessing.

![Demo: asking a question, opening the cited source, and asking something the document does not cover](docs/demo.gif)

It is a **retrieval-augmented generation (RAG)** application: hybrid search (semantic vectors + BM25 keywords) finds the relevant passages, a Groq-hosted LLM answers from them, and the answer is streamed to the browser.

| Answers with page sources | Scanned documents (OCR) | Live model menu |
|---|---|---|
| ![Answer with its source passage](docs/answer-with-sources.png) | ![English question about a scanned Turkish contract](docs/scanned-document.png) | ![Models that are live on Groq](docs/model-menu.png) |

## Features

- **Hybrid retrieval**: semantic search (65%) and BM25 keyword search (35%) merged into a single ranking, so both meaning and exact terms (names, numbers, codes) are matched.
- **Multilingual embeddings** with `intfloat/multilingual-e5-small`, running locally on CPU.
- **Scanned PDFs**: pages without a text layer are read with OCR (built-in engine on Windows, Tesseract in Docker).
- **Streaming answers** over Server-Sent Events (SSE) with a live typing effect.
- **Grounded answers with citations**: answers use only the document and cite file and page. If the document does not contain the answer, the assistant says so instead of guessing.
- **Answers in the language of the question** (English or Turkish), whatever language the document is in.
- **English and Turkish interface**, switchable in the top bar.
- **Resilient LLM layer**: automatic fallback to backup models if the selected model is unavailable or rate-limited, and the UI is notified when a switch happens.
- **Persistent chat history** in SQLite, so past conversations survive restarts.
- **Upload in the browser**: PDF, DOCX and PPTX, up to 100 MB by default.
- **Fully configurable models**: no model is hard-wired. See [Choosing LLM models](#choosing-llm-models).

## How it works

```mermaid
flowchart TD
    subgraph Indexing["Indexing (once per document)"]
        A[PDF / DOCX / PPTX] --> B[Extract text<br/>OCR for scanned pages]
        B --> C[Split into overlapping chunks]
        C --> D[Embed with multilingual-e5-small]
        D --> E[(Chroma<br/>vector store)]
        C --> F[BM25 keyword index]
    end
    Q[Question] --> G[Hybrid search<br/>65% semantic + 35% keyword]
    E --> G
    F --> G
    G --> H{Related to the<br/>document?}
    H -- no --> N[Not found in the document]
    H -- yes --> I[Top 5 chunks + chat history]
    I --> J[Groq LLM<br/>falls back to another model on failure]
    J -- answer is not in the chunks --> N
    J --> K[Streamed answer with page citations]
```

## Tech stack

| Area | Technology |
|---|---|
| API / server | FastAPI, Uvicorn, Server-Sent Events |
| LLM | Groq API (`groq` SDK) |
| Embeddings | `sentence-transformers`, `langchain-huggingface` (`intfloat/multilingual-e5-small`) |
| Vector store | Chroma via `langchain-chroma` |
| Keyword search | `rank-bm25` |
| Document loading | `pypdfium2`, `python-docx`, `python-pptx`, OCR with `winocr` (Windows) or Tesseract (Linux) |
| Persistence | SQLite |
| Frontend | Static HTML / CSS / JavaScript |

## Quick start

**Prerequisites:** Python 3.11 (the version the pinned requirements are tested with) and a free [Groq API key](https://console.groq.com/keys).

```bash
git clone https://github.com/HasretIrmak/local-docs-rag-assistant.git
cd local-docs-rag-assistant

python -m venv .venv
source .venv/bin/activate        # Windows (Git Bash): source .venv/Scripts/activate

pip install -r requirements.txt

cp .env.example .env             # then put your Groq API key into .env
python main.py
```

`python main.py` starts the server and opens `http://127.0.0.1:8000` in your browser. The embedding model is downloaded from Hugging Face on the first run, so the first start takes longer.

### With Docker

```bash
cp .env.example .env             # then put your Groq API key into .env
docker compose up --build
```

Open `http://localhost:8000`. The first build produces a 3.5 GB image (Python, PyTorch for CPU, the embedding model, Tesseract) and takes several minutes; later starts take seconds. Uploads, the index and chat history are kept in the `rag_data` volume. `docker compose down` stops the app and keeps the data; `docker compose down -v` also deletes the data.

### Deploying to a server

The app has no login, so the compose file only publishes it on `127.0.0.1`. To put it on a server, keep it that way and place a reverse proxy with HTTPS and authentication (for example Caddy or nginx) in front. Plan for at least 2 GB of RAM and 10 GB of disk.

## Try it with the demo documents

The [`demo/`](demo) folder has three fictional sample documents that appear in the app automatically: an employee handbook, a product manual and a scanned rental contract. [`demo/README.md`](demo/README.md) lists questions to try.

## Configuration

Settings are read from environment variables or from a local `.env` file (git-ignored). Real environment variables take precedence over `.env`.

| Variable | Default | Description |
|---|---|---|
| `GROQ_API_KEY` | none (required) | Your Groq API key. |
| `RAG_GROQ_MODEL` | `qwen/qwen3.8-27b` | Default model, until another one is picked in the UI. |
| `RAG_FALLBACK_MODELS` | `openai/gpt-oss-120b,openai/gpt-oss-20b` | Comma-separated backup models, tried in order. |
| `HF_TOKEN` | none | Optional Hugging Face token; removes the rate-limit warning at startup. |
| `RAG_OCR_LANGUAGE` | `tr` | Language of scanned PDFs. Needs the matching Windows language pack, or Tesseract data (the Docker image has `tr` and `en`). |
| `SEARXNG_URL` | `https://searx.be` | Preferred SearXNG instance (see `config.py`). |
| `RAG_DEBUG` | `0` | Set to `1` for verbose logging. |
| `RAG_SCAN_LOCAL_FOLDERS` | `0` | Set to `1` to also list documents from Desktop, Documents and Downloads. |
| `RAG_MAX_UPLOAD_MB` | `100` | Upload size limit. |
| `RAG_RELEVANCE_THRESHOLD` | `0.73` | Minimum similarity before the LLM is asked; below it the answer is "not found". |
| `RAG_DATA_DIR` | project folder | Where uploads, the index and chat history are stored. |
| `RAG_HOST`, `RAG_PORT` | `127.0.0.1`, `8000` | Address the server listens on. |
| `RAG_OPEN_BROWSER` | `1` | Set to `0` to not open the browser at startup. |

Retrieval parameters (chunk size and overlap, top-k values, score weights, thresholds) live in [`config.py`](config.py).

## Choosing LLM models

Hosted model catalogs change frequently: providers retire models and replace them with new ones. For that reason the app asks Groq which models are live instead of relying on a fixed list:

- The **model menu** (top right) lists every chat-capable model currently available to your key, with context size and price. **Refresh** re-fetches the list; otherwise it is cached for 10 minutes. Speech, guard and very small-context models are filtered out.
- Your choice is remembered in the browser, and each conversation keeps its own model.
- If the selected model is retired, rate-limited or failing, the next available model answers and the UI tells you about the switch.

To change the default model and the fallback order, set these in your `.env` and restart:

```bash
RAG_GROQ_MODEL=<primary-model-id>
RAG_FALLBACK_MODELS=<backup-model-id-1>,<backup-model-id-2>
```

## Project structure

```
.
├── main.py            # Entry point: starts the server and opens the browser
├── server.py          # FastAPI app and SSE streaming endpoints
├── config.py          # Settings, model chain, retrieval parameters
├── llm.py             # Groq client, prompts, streaming with model fallback
├── retrieval.py       # Hybrid retrieval (semantic + BM25)
├── embeddings.py      # Embedding model and vector store
├── preprocessing.py   # Document loading and chunking
├── ocr.py             # OCR for scanned PDF pages
├── documents.py       # Document library and uploads
├── memory.py          # Conversation memory
├── database.py        # SQLite chat history
├── utils.py           # Text helpers and web search
├── messages.py        # Server messages in English and Turkish
├── demo/              # Sample documents
├── docs/              # Screenshots
├── tests/             # pytest suite (offline, no API key needed)
├── Dockerfile, docker-compose.yml
├── static/            # Web UI (index.html, app.js, i18n.js, style.css)
├── requirements.txt
└── .env.example
```

## Development

```bash
pip install -r requirements-dev.txt
ruff check .
pytest
```

The tests run offline with a fake LLM and fake embeddings. GitHub Actions runs the same checks and builds the Docker image on every push to `main` and on pull requests.

## Privacy

Documents, embeddings, the vector store, and chat history stay on the machine that runs the app. When you ask a question, the question, the retrieved text chunks, and recent chat history are sent to the Groq API to generate the answer.

## Limitations

- Single-user tool without authentication. Do not expose it to the internet without a proxy that adds a login.
- Each chat covers one document.
- Summaries of long documents are based on the opening and samples from the rest, not on every page.
- Answer quality depends on the chosen model and on how well the text can be extracted, especially from scans.
- The free Groq plan has rate limits; when they are reached the app switches models, or asks you to wait.
