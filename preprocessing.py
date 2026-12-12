"""Document loading (PDF, DOCX, PPTX) and chunking."""
import logging
import re
from pathlib import Path
from typing import List

from langchain_core.documents import Document
from langchain_text_splitters import RecursiveCharacterTextSplitter

from config import CHUNK_OVERLAP, CHUNK_SIZE
from ocr import ocr_available, ocr_pdf_page

logger = logging.getLogger("rag.documents")

SUPPORTED_EXTENSIONS = {".pdf", ".docx", ".pptx"}
# A page with fewer characters than this is treated as having no text layer.
MIN_PAGE_TEXT = 20


class DocumentError(Exception):
    """A document cannot be used; the message is shown to the user."""


def clean_text(text: str) -> str:
    text = text.replace("\x00", " ").replace("\r\n", "\n")
    text = re.sub(r"[ \t]+", " ", text)
    return re.sub(r"\n{3,}", "\n\n", text).strip()


def _load_pdf(path: Path) -> List[Document]:
    import pypdfium2 as pdfium

    docs = []
    ocr_pages = 0
    pdf = pdfium.PdfDocument(str(path))
    try:
        for i in range(len(pdf)):
            page = pdf[i]
            text = page.get_textpage().get_text_bounded()
            if len(text.strip()) < MIN_PAGE_TEXT:
                if ocr_pages == 0:
                    logger.info("%s has pages without a text layer, running OCR", path.name)
                ocr_pages += 1
                text = ocr_pdf_page(page) or text
            docs.append(Document(page_content=text, metadata={"page": i}))
    finally:
        pdf.close()
    return docs


def _table_text(table) -> str:
    return "\n".join(" | ".join(cell.text.strip() for cell in row.cells) for row in table.rows)


# DOCX/PPTX are read directly instead of through `unstructured`, whose libmagic
# dependency can crash the whole Python process on Windows.
def _load_docx(path: Path) -> List[Document]:
    from docx import Document as open_docx
    from docx.table import Table

    parts = [
        _table_text(block) if isinstance(block, Table) else block.text
        for block in open_docx(str(path)).iter_inner_content()
    ]
    return [Document(page_content="\n".join(p for p in parts if p.strip()))]


def _shape_texts(shapes):
    for shape in shapes:
        if hasattr(shape, "shapes"):  # group
            yield from _shape_texts(shape.shapes)
        elif shape.has_text_frame:
            yield shape.text_frame.text
        elif getattr(shape, "has_table", False):
            yield _table_text(shape.table)


def _load_pptx(path: Path) -> List[Document]:
    from pptx import Presentation

    return [
        # Zero-based like PDF pages, so slide numbers work as page citations.
        Document(
            page_content="\n".join(t for t in _shape_texts(slide.shapes) if t.strip()),
            metadata={"page": i},
        )
        for i, slide in enumerate(Presentation(str(path)).slides)
    ]


_LOADERS = {".pdf": _load_pdf, ".docx": _load_docx, ".pptx": _load_pptx}


def load_document(path: Path) -> List[Document]:
    """Return one Document per page (PDF), slide (PPTX) or file (DOCX)."""
    extension = path.suffix.lower()
    loader = _LOADERS.get(extension)
    if loader is None:
        raise DocumentError(f"Desteklenmeyen dosya formatı: {extension or path.name}")
    try:
        raw_docs = loader(path)
    except Exception as e:
        logger.warning("Could not read %s: %s: %s", path.name, type(e).__name__, e)
        raise DocumentError("Dosya okunamadı. Bozuk veya parola korumalı olabilir.") from e

    docs = []
    for doc in raw_docs:
        text = clean_text(doc.page_content)
        if text:
            docs.append(Document(page_content=text, metadata=dict(doc.metadata)))
    if not docs:
        message = "Bu belgede okunabilir metin bulunamadı."
        if extension == ".pdf" and not ocr_available():
            message += " Belge taranmış görünüyor ve bu sistemde OCR desteği yok."
        raise DocumentError(message)
    return docs


def split_documents(docs: List[Document]) -> List[Document]:
    """Split into overlapping chunks, numbered from 1 in document order."""
    splitter = RecursiveCharacterTextSplitter(
        chunk_size=CHUNK_SIZE,
        chunk_overlap=CHUNK_OVERLAP,
        separators=["\n\n", "\n", ". ", " ", ""],
    )
    chunks = splitter.split_documents(docs)
    for number, chunk in enumerate(chunks, 1):
        chunk.metadata["chunk"] = number
    return chunks
