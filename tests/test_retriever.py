"""Check the file-backed retrievers without downloading an embedding model."""

import importlib
import sys
from unittest.mock import Mock

import pytest


@pytest.fixture(
    params=["memoryos-pypi", "memoryos-playground", "memoryos-mcp.memoryos"]
)
def backend(request, monkeypatch):
    monkeypatch.setitem(sys.modules, "sentence_transformers", Mock())
    mid_term = importlib.import_module(f"{request.param}.mid_term")
    retriever = importlib.import_module(f"{request.param}.retriever")
    monkeypatch.setattr(mid_term, "get_embedding", lambda *a, **kw: [1.0, 0.0])
    return mid_term.MidTermMemory, retriever.Retriever


def test_multi_topic_page_only_uses_one_slot(backend, tmp_path):
    memory_type, retriever_type = backend
    path = str(tmp_path / "memory.json")
    memory = memory_type(path, client=None)
    # The updater can insert a single conversation under two summaries.
    shared = {"page_id": "shared", "page_embedding": [1.0, 0.0]}
    other = {"page_id": "other", "page_embedding": [0.8, 0.6]}
    memory.add_session("Travel", [shared, other])
    memory.add_session("Work", [shared])

    memory = memory_type(path, client=None)
    knowledge = Mock()
    knowledge.search_user_knowledge.return_value = []
    retriever = retriever_type(memory, knowledge, queue_capacity=2)
    result = retriever.retrieve_context("recent trip", user_id="traveler")

    assert [p["page_id"] for p in result["retrieved_pages"]] == ["shared", "other"]


def test_best_hit_wins_and_unidentified_pages_stay_distinct(backend):
    _, retriever_type = backend
    memory = Mock()
    memory.search_sessions.return_value = [
        {
            "matched_pages": [
                {"score": 0.8, "page_data": {"page_id": "p", "text": "lower"}},
                {"score": 0.7, "page_data": {"text": "first"}},
            ]
        },
        {
            "matched_pages": [
                {"score": 0.9, "page_data": {"page_id": "p", "text": "higher"}},
                {"score": 0.7, "page_data": {"text": "second"}},
            ]
        },
    ]
    knowledge = Mock()
    knowledge.search_user_knowledge.return_value = []
    retriever = retriever_type(memory, knowledge, queue_capacity=3)
    pages = retriever.retrieve_context("query", user_id="u")["retrieved_pages"]
    assert [p["text"] for p in pages] == ["higher", "first", "second"]


def test_distinct_pages_survive_equal_scores(backend):
    _, retriever_type = backend
    memory = Mock()
    memory.search_sessions.return_value = [
        {"matched_pages": [{"score": 1.0, "page_data": {"page_id": key}}]}
        for key in ("one", "two", "three")
    ]
    knowledge = Mock()
    knowledge.search_user_knowledge.return_value = []
    retriever = retriever_type(memory, knowledge, queue_capacity=2)
    pages = retriever.retrieve_context("query", user_id="u")["retrieved_pages"]
    assert [p["page_id"] for p in pages] == ["one", "two"]
