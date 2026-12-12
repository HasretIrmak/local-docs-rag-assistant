import json

import pytest
from fastapi.testclient import TestClient

import server
from messages import MESSAGES


@pytest.fixture
def client():
    with TestClient(server.app) as c:
        yield c


@pytest.fixture
def fake_llm(monkeypatch):
    """Replace the LLM; returns the recorded prompts and lets a test set the answer."""
    state = {"answer": "It is 38 months [1].", "prompts": []}

    def stream_answer(system, user, model=None):
        state["prompts"].append((system, user))
        yield {"type": "text", "content": state["answer"]}
        yield {"type": "done", "model": "fake"}

    monkeypatch.setattr(server.llm_client, "stream_answer", stream_answer)
    return state


def start_chat(client, handbook):
    with open(handbook, "rb") as f:
        upload = client.post("/api/documents", files={"file": ("handbook.docx", f)})
    assert upload.status_code == 201, upload.text
    return client.post("/api/sessions", json={"doc_path": upload.json()["path"], "model_name": "fake"}).json()["id"]


def ask(client, session_id, question):
    response = client.post("/api/chat/stream", json={"session_id": session_id, "question": question})
    assert response.status_code == 200, response.text
    return [json.loads(line[5:]) for line in response.text.splitlines() if line.startswith("data:")]


def test_answer_cites_its_source(client, handbook, fake_llm):
    session_id = start_chat(client, handbook)
    end = ask(client, session_id, "What is the warranty period of the Filiz robot?")[-1]
    assert end["type"] == "end" and not end["not_found"]
    assert [(s["number"], s["source"]) for s in end["context"]] == [(1, "handbook.docx")]
    assert "38 months" in end["context"][0]["content"]
    assert "38 months" in fake_llm["prompts"][0][0]

    stored = client.get(f"/api/sessions/{session_id}").json()["messages"]
    assert [m["role"] for m in stored] == ["user", "assistant"]
    assert stored[1]["context"] == end["context"]


def test_unrelated_question_is_not_sent_to_the_llm(client, handbook, fake_llm):
    end = ask(client, start_chat(client, handbook), "photosynthesis chlorophyll")[-1]
    assert end["not_found"] and end["answer"] == "I couldn't find this in the document."
    assert fake_llm["prompts"] == []


def test_not_found_marker_becomes_a_localized_message(client, handbook, fake_llm):
    fake_llm["answer"] = "NOT_FOUND"
    end = ask(client, start_chat(client, handbook), "Filiz robot warranty rengi nedir?")[-1]
    assert end["not_found"] and end["context"] == []
    assert end["answer"] == "Bunu belgede bulamadım."


def test_unreadable_upload_is_rejected_and_removed(client):
    response = client.post("/api/documents", files={"file": ("broken.pdf", b"not a pdf")})
    assert response.status_code == 422
    assert "broken.pdf" not in [d["name"] for d in client.get("/api/documents").json()["documents"]]


def test_session_for_a_file_outside_the_library_is_refused(client, handbook):
    assert client.post("/api/sessions", json={"doc_path": str(handbook)}).status_code == 404


def test_missing_key_is_reported(client):
    session_id = client.post("/api/sessions", json={"doc_path": server.GENERAL_MODE}).json()["id"]
    events = ask(client, session_id, "hello there")
    assert events[-1]["type"] == "error" and "GROQ_API_KEY" in events[-1]["content"]


def test_health_and_page(client):
    assert client.get("/api/health").json() == {"status": "ok"}
    assert client.get("/").status_code == 200


@pytest.mark.parametrize("question, language", [
    ("Melek yatırımcı nedir?", "Turkish"), ("fotosentez nedir", "Turkish"), ("What is venture capital?", "English"),
    ("Was ist Risikokapital?", "the same language as the question"),
])
def test_answer_language(question, language):
    assert server.answer_language(question) == language


def test_server_messages_follow_the_ui_language(client):
    def error(language):
        files = {"file": ("notes.txt", b"hello")}
        return client.post("/api/documents", files=files, headers={"X-UI-Language": language}).json()["detail"]

    assert error("tr") == MESSAGES["tr"]["upload_type"]
    assert error("en") == error("xx") == MESSAGES["en"]["upload_type"]


def test_streamed_errors_follow_the_ui_language(client):
    session_id = client.post("/api/sessions", json={"doc_path": server.GENERAL_MODE}).json()["id"]
    response = client.post(
        "/api/chat/stream", json={"session_id": session_id, "question": "hi"}, headers={"X-UI-Language": "tr"}
    )
    assert MESSAGES["tr"]["key_missing"] in response.text


def test_translations_are_complete():
    assert MESSAGES["en"].keys() == MESSAGES["tr"].keys()
