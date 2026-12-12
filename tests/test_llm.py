from types import SimpleNamespace

import pytest

import llm
from llm import GroqLLMClient, cited_numbers, is_chat_model, is_not_found, normalize_citations


class ApiError(Exception):
    def __init__(self, status_code):
        super().__init__(f"HTTP {status_code}")
        self.status_code = status_code


def make_client(monkeypatch, behaviour, live=("a", "b", "c")):
    """Client whose models answer with a list of text pieces; an exception in it is raised."""
    calls = []

    def create(model, **kwargs):
        calls.append(model)

        def stream():
            for piece in behaviour[model]:
                if isinstance(piece, Exception):
                    raise piece
                yield SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=piece))])
        return stream()

    monkeypatch.setattr(llm, "MODEL_CHAIN", ["a", "b"])
    client = GroqLLMClient(api_key="", model_name="a")
    client.groq_client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    client.catalog = {m: {"id": m, "created": i} for i, m in enumerate(live)}
    monkeypatch.setattr(client, "refresh_catalog", lambda force=False: None)
    return client, calls


def answer_of(events):
    text = ""
    for e in events:
        text = "" if e["type"] == "reset" else text + e["content"] if e["type"] == "text" else text
    return text


def test_first_model_answers(monkeypatch, caplog):
    client, calls = make_client(monkeypatch, {"a": ["Hel", "lo"]})
    with caplog.at_level("INFO", logger="rag.llm"):
        events = list(client.stream_answer("s", "u", "a"))
    assert answer_of(events) == "Hello" and calls == ["a"]
    assert events[-1] == {"type": "done", "model": "a"}
    assert "Answered by a" in caplog.text


@pytest.mark.parametrize("failure", [[ApiError(429)], [ApiError(500)], []])
def test_falls_back_on_rate_limit_error_and_empty_answer(monkeypatch, failure):
    client, calls = make_client(monkeypatch, {"a": failure, "b": ["ok"]})
    events = list(client.stream_answer("s", "u", "a"))
    assert calls == ["a", "b"]
    assert [e["type"] for e in events] == ["model_switched", "text", "done"]
    assert events[0]["switched_model"] == "b"


def test_partial_answer_is_discarded_when_a_model_fails_midway(monkeypatch):
    client, _ = make_client(monkeypatch, {"a": ["half an ans", ApiError(503)], "b": ["full answer"]})
    events = list(client.stream_answer("s", "u", "a"))
    assert "reset" in [e["type"] for e in events]
    assert answer_of(events) == "full answer"


def test_error_when_every_model_fails(monkeypatch):
    client, calls = make_client(monkeypatch, {m: [ApiError(429)] for m in "abc"})
    events = list(client.stream_answer("s", "u", "a"))
    assert calls == ["a", "b", "c"]
    assert [e["type"] for e in events] == ["error"]


def test_invalid_key_stops_immediately(monkeypatch):
    client, calls = make_client(monkeypatch, {m: [ApiError(401)] for m in "abc"})
    assert [e["type"] for e in client.stream_answer("s", "u", "a")] == ["error"]
    assert calls == ["a"]


def test_retired_model_is_replaced(monkeypatch):
    client, calls = make_client(monkeypatch, {"b": ["ok"]}, live=("b",))
    events = list(client.stream_answer("s", "u", "retired"))
    assert calls == ["b"] and events[0]["original_model"] == "retired"
    assert client.default_model == "b"


def test_only_chat_models_are_listed():
    assert is_chat_model({"id": "openai/gpt-oss-20b", "context_window": 131072})
    assert not is_chat_model({"id": "whisper-large-v3", "context_window": 448})
    assert not is_chat_model({"id": "x-guard", "context_window": 131072})
    assert not is_chat_model({"id": "x", "context_window": 131072, "output_modalities": ["speech"]})


def test_citation_and_not_found_parsing():
    text = normalize_citations("A [1]. B [2][3], C [4, 5], D 【6】, E 【7†L1】, year [sic]")
    assert cited_numbers(text) == [1, 2, 3, 4, 5, 6, 7] and "【" not in text
    assert is_not_found(" NOT_FOUND.\n") and not is_not_found("It was NOT_FOUND in 1990")
