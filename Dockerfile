FROM python:3.11-slim

# OCR for scanned PDFs (English data is included in tesseract-ocr).
RUN apt-get update \
    && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-tur \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 HF_HOME=/opt/huggingface

# Dependencies first: these layers are reused as long as requirements.txt is unchanged.
# The CPU build of torch avoids several GB of CUDA libraries.
COPY requirements.txt .
RUN pip install --no-cache-dir "$(grep '^torch==' requirements.txt)" --index-url https://download.pytorch.org/whl/cpu \
    && pip install --no-cache-dir -r requirements.txt

# Bake the embedding model into the image, so containers start fast and offline.
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('intfloat/multilingual-e5-small')"
ENV HF_HUB_OFFLINE=1

COPY . .

# Run as an unprivileged user. All user data lives in /data (a volume).
RUN useradd --create-home app && mkdir /data && chown app /data
USER app
VOLUME /data
ENV RAG_DATA_DIR=/data RAG_HOST=0.0.0.0 RAG_PORT=8000 RAG_OPEN_BROWSER=0

EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=60s \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/health', timeout=4)"]
CMD ["python", "main.py"]
