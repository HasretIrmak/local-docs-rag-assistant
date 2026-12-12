import io

import pytest
from langchain_core.documents import Document

import documents
import embeddings
from config import CHUNK_SIZE
from preprocessing import DocumentError, load_document, split_documents


def test_chunks_respect_size_overlap_and_numbering():
    text = " ".join(f"word{i}" for i in range(600))
    chunks = split_documents([Document(page_content=text, metadata={"page": 4})])
    assert len(chunks) > 1
    assert all(len(c.page_content) <= CHUNK_SIZE for c in chunks)
    assert [c.metadata["chunk"] for c in chunks] == list(range(1, len(chunks) + 1))
    assert all(c.metadata["page"] == 4 for c in chunks)
    # The end of one chunk is repeated at the start of the next.
    assert chunks[1].page_content.split()[0] in chunks[0].page_content.split()


def test_docx_tables_are_read(tmp_path):
    from docx import Document as new_docx
    doc = new_docx()
    table = doc.add_table(1, 2)
    table.cell(0, 0).text, table.cell(0, 1).text = "Engineering", "31"
    doc.save(tmp_path / "t.docx")
    assert "Engineering | 31" in load_document(tmp_path / "t.docx")[0].page_content


def test_pptx_slides_become_pages(tmp_path):
    from pptx import Presentation
    deck = Presentation()
    for title in ("First slide title", "Second slide title"):
        deck.slides.add_slide(deck.slide_layouts[5]).shapes.title.text = title
    deck.save(tmp_path / "d.pptx")
    docs = load_document(tmp_path / "d.pptx")
    assert [(d.page_content, d.metadata["page"]) for d in docs] == [
        ("First slide title", 0), ("Second slide title", 1)
    ]


def test_pdf_without_text_uses_ocr_and_reports_when_nothing_is_found(tmp_path, monkeypatch):
    import pypdfium2

    import preprocessing
    pdf = pypdfium2.PdfDocument.new()
    pdf.new_page(200, 200)
    pdf.save(str(tmp_path / "scan.pdf"))
    pdf.close()

    monkeypatch.setattr(preprocessing, "ocr_pdf_page", lambda page: "text recognised by ocr")
    assert load_document(tmp_path / "scan.pdf")[0].page_content == "text recognised by ocr"

    monkeypatch.setattr(preprocessing, "ocr_pdf_page", lambda page: "")
    with pytest.raises(DocumentError):
        load_document(tmp_path / "scan.pdf")


def test_corrupt_and_unsupported_files_raise_document_error(tmp_path):
    (tmp_path / "broken.pdf").write_bytes(b"not a pdf")
    (tmp_path / "notes.txt").write_text("hello")
    for name in ("broken.pdf", "notes.txt"):
        with pytest.raises(DocumentError):
            load_document(tmp_path / name)


def test_upload_name_is_sanitized_and_duplicates_are_reused():
    first = documents.save_upload("../../evil/..\\report.pdf", io.BytesIO(b"one"))
    assert first.parent == documents.UPLOAD_DIR
    assert first.name == "report.pdf"
    assert documents.save_upload("report.pdf", io.BytesIO(b"one")) == first
    assert documents.save_upload("report.pdf", io.BytesIO(b"two")).name == "report (2).pdf"


def test_upload_rejects_wrong_type_empty_and_oversized(monkeypatch):
    monkeypatch.setattr(documents, "MAX_UPLOAD_MB", 1)
    for name, data in (("a.exe", b"x"), ("empty.pdf", b""), ("big.pdf", b"x" * (1024 * 1024 + 1))):
        with pytest.raises(DocumentError):
            documents.save_upload(name, io.BytesIO(data))
    assert not list(documents.UPLOAD_DIR.glob(".*.part"))


def test_files_outside_the_library_are_not_served(handbook):
    assert documents.find_document(path=str(handbook)) is None


def test_interrupted_indexing_is_redone(handbook, monkeypatch):
    real_add = embeddings.Chroma.add_documents
    with monkeypatch.context() as m:
        def fail(self, docs, **kwargs):
            real_add(self, docs[:1])
            raise RuntimeError("stopped halfway")
        m.setattr(embeddings.Chroma, "add_documents", fail)
        with pytest.raises(DocumentError):
            embeddings.open_index(handbook)
    marker, = embeddings.CACHE_DIR.glob("*.building")

    # Simulate the restart in a new folder: Windows keeps the old files locked as long
    # as this process runs.
    monkeypatch.setattr(embeddings, "CACHE_DIR", embeddings.CACHE_DIR.parent / "restarted")
    partial = embeddings.CACHE_DIR / marker.stem
    partial.mkdir(parents=True)
    (partial / "leftover").touch()
    (embeddings.CACHE_DIR / marker.name).touch()

    store = embeddings.open_index(handbook)
    assert len(store.get()["ids"]) == len(split_documents(load_document(handbook)))
    assert not (partial / "leftover").exists()
    assert not list(embeddings.CACHE_DIR.glob("*.building"))
