import pytest
from langchain_core.documents import Document

from embeddings import open_index
from memory import contextualize_question, pair_turns
from retrieval import (
    build_document_index,
    chunks_of_page,
    hybrid_search,
    is_summary_request,
    requested_page,
    summary_chunks,
)


@pytest.fixture
def index(handbook):
    return build_document_index(open_index(handbook))


@pytest.mark.parametrize("question, expected", [
    ("What is the warranty period of the Filiz robot?", "38 months"),
    ("How many vacation days do employees receive?", "23 vacation days"),
    ("How fast are critical incidents answered by support?", "95 minutes"),
])
def test_right_chunk_is_ranked_first(index, question, expected):
    chunks, relevant = hybrid_search(index, question)
    assert relevant
    assert expected in chunks[0].page_content


def test_unrelated_question_is_not_relevant(index):
    assert hybrid_search(index, "photosynthesis chlorophyll")[1] is False


def test_single_chunk_document_is_searchable(tmp_path):
    # BM25 scores are negative here, which used to hide a good semantic match.
    from docx import Document as new_docx
    doc = new_docx()
    doc.add_paragraph("The sales target for 2027 is 412 robots.")
    doc.save(tmp_path / "one.docx")
    chunks, relevant = hybrid_search(
        build_document_index(open_index(tmp_path / "one.docx")), "What is the sales target for 2027?"
    )
    assert relevant and "412" in chunks[0].page_content


@pytest.mark.parametrize("question, page", [
    ("3. sayfada ne yazıyor?", 3), ("21. sayfayı açıkla", 21), ("sayfa 12", 12), ("What is on page 7?", 7),
    ("ilk sayfa", 1), ("third page", 3), ("10 sayfalık bir özet yaz", None), ("Garanti süresi nedir?", None),
])
def test_requested_page(question, page):
    assert requested_page(question) == page


def test_chunks_of_page_uses_one_based_numbers():
    chunks = [Document(page_content=str(p), metadata={"page": p}) for p in range(3)]
    assert [c.page_content for c in chunks_of_page(chunks, 1)] == ["0"]


def test_summary_covers_the_whole_document():
    assert is_summary_request("bu pdfi benim için özetle")
    assert is_summary_request("What is this document about?")
    chunks = [Document(page_content=str(i)) for i in range(100)]
    picked = [int(c.page_content) for c in summary_chunks(chunks)]
    assert picked[:4] == [0, 1, 2, 3] and picked == sorted(set(picked)) and picked[-1] > 80
    assert summary_chunks(chunks[:3]) == chunks[:3]


def test_unanswered_question_does_not_shift_the_history():
    messages = [{"role": r, "content": c} for r, c in (("user", "lost"), ("user", "q"), ("assistant", "a"))]
    assert pair_turns(messages) == [("q", "a")]


def test_follow_up_is_contextualized():
    turns = [("Penisilin nedir?", "...")]
    assert contextualize_question("Bunu kim buldu?", turns) == "Penisilin nedir? Bunu kim buldu?"
    assert contextualize_question("Garanti süresi kaç ay?", turns) == "Garanti süresi kaç ay?"
