"""Tests for Gravity AI Living Hybrid Memory (FTS5 + Cosine + MEMORY.md + Sessions)."""

import pytest
from kernel.memory import WorkspaceMemory, _cosine_similarity


def test_memory_crud_and_fts5_search(temp_workspace):
    mem = WorkspaceMemory(temp_workspace)
    with pytest.raises(ValueError):
        mem.save_memory("   ", category="fact", compute_embedding=False)

    saved = mem.save_memory("El proyecto usa FastAPI en el puerto 7860", category="fact", compute_embedding=False)
    pinned = mem.save_memory("Siempre responder en español técnico", category="rule", pinned=True, compute_embedding=False)

    assert len(mem.list_memories()) == 2
    hits = mem.hybrid_search("puerto 7860 FastAPI", top_k=3, use_embeddings=False)
    assert any(h["id"] == saved["id"] for h in hits)

    md = mem.read_memory_md()
    assert "Siempre responder en español técnico" in md

    assert mem.delete_memory(saved["id"]) is True
    assert mem.delete_memory(pinned["id"]) is True
    assert "Siempre responder en español técnico" not in mem.read_memory_md()
    assert len(mem.list_memories()) == 0


def test_cosine_similarity_math():
    assert round(_cosine_similarity([1.0, 0.0], [1.0, 0.0]), 5) == 1.0
    assert round(_cosine_similarity([1.0, 0.0], [0.0, 1.0]), 5) == 0.0


def test_sessions_persistence_and_latest_pagination(temp_workspace):
    mem = WorkspaceMemory(temp_workspace)
    s = mem.create_session(title="Refactor core", mode="build", model="Gemma-4-E4B-it-GGUF")
    for i in range(1, 8):
        mem.append_message(s["id"], "user", f"msg-{i}")
    mem.append_message(s["id"], "assistant", "Listo", reasoning="pensando...")

    latest = mem.get_messages(s["id"], limit=3)
    assert [m["content"] for m in latest] == ["msg-6", "msg-7", "Listo"]
    assert latest[-1]["reasoning"] == "pensando..."
    assert mem.delete_session(s["id"]) is True
    assert mem.get_messages(s["id"]) == []
