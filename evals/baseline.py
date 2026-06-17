"""Vanilla-RAG baseline: vector-only retrieval + the same generator, no graph.

This is the control for Phase 5. It reuses `backend.retrieval.vector_search`
(same embeddings, same index) and `backend.answer.generate_answer` (same
Groq model, same prompt), but the context has an empty subgraph and an empty
entity list -- so the generator never sees CITES/MENTIONS_METHOD edges and
the entity-not-in-corpus refusal guard never fires (an empty `entities` list
is falsy, so that check is skipped entirely).
"""

from backend import retrieval

TOP_K = 5


def baseline_context(driver, query, top_k=TOP_K):
    result = retrieval.vector_search(driver, query, top_k=top_k)
    return {
        "chunks": result["chunks"],
        "subgraph": {"nodes": [], "edges": []},
        "route_taken": "vanilla-rag (vector-only baseline)",
        "classification": {"hop_type": "n/a", "entities": []},
        "entities": [],
    }
