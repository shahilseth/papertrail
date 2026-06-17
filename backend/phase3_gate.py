"""Phase 3 gate: planner routing + graph/hybrid vs vector-only comparison.

Run with: python -m backend.phase3_gate
"""

import sys

from dotenv import load_dotenv

from backend import db, retrieval
from backend.planner import assemble_context

MULTI_HOP_QUERIES = [
    "Which papers cite both 'Attention Is All You Need' and "
    "'Deep Residual Learning for Image Recognition'?",
    "What papers build on 'Attention Is All You Need' through a two-hop "
    "citation chain -- papers that cite papers that cite it?",
    "Which papers cite both 'Attention Is All You Need' and "
    "'An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale', "
    "bridging NLP and vision transformer research?",
]

SINGLE_HOP_QUERY = "What papers discuss graph neural networks for recommendation systems?"


def print_chunks(chunks, limit=8):
    if not chunks:
        print("    (no results)")
        return
    for c in chunks[:limit]:
        extra = []
        if "score" in c:
            extra.append(f"score={c['score']}")
        if "hop_distance" in c:
            extra.append(f"hop={c['hop_distance']}")
        if "relation" in c:
            extra.append(f"relation={c['relation']}")
        extra_str = f"  [{', '.join(extra)}]" if extra else ""
        print(f"    - {c['title']!r} ({c['year']}){extra_str}")
    if len(chunks) > limit:
        print(f"    ... and {len(chunks) - limit} more")


def run_multi_hop(driver, query, idx):
    print(f"\n{'='*80}")
    print(f"MULTI-HOP QUERY {idx}: {query}")
    print("=" * 80)

    context = assemble_context(driver, query)

    print(f"\nClassification: {context['classification']}")
    print("Entity resolution:")
    for e in context["entities"]:
        print(f"  - {e}")
    print(f"\nRoute taken: {context['route_taken']}")

    print(f"\n--- {context['route_taken'].split(' ')[0].upper()} RESULT ({len(context['chunks'])} chunks) ---")
    print_chunks(context["chunks"])

    vector_result = retrieval.vector_search(driver, query, top_k=5)
    print(f"\n--- VECTOR-ONLY RESULT (same query text, top-5) ---")
    print_chunks(vector_result["chunks"])

    graph_ids = {c["openalex_id"] for c in context["chunks"]}
    vector_ids = {c["openalex_id"] for c in vector_result["chunks"]}
    overlap = graph_ids & vector_ids
    print(f"\nOverlap between graph/hybrid result set and vector-only top-5: {len(overlap)} paper(s)")
    if overlap:
        for oid in overlap:
            title = next(c["title"] for c in context["chunks"] if c["openalex_id"] == oid)
            print(f"  - shared: {title!r}")
    else:
        print("  -> vector-only top-5 misses the graph/hybrid result set entirely.")

    return context


def run_single_hop(driver):
    print(f"\n{'='*80}")
    print(f"SINGLE-HOP QUERY: {SINGLE_HOP_QUERY}")
    print("=" * 80)

    context = assemble_context(driver, SINGLE_HOP_QUERY)
    print(f"\nClassification: {context['classification']}")
    print(f"Route taken: {context['route_taken']}")
    print(f"\n--- RESULT ({len(context['chunks'])} chunks) ---")
    print_chunks(context["chunks"])

    assert context["route_taken"].startswith("vector-only"), (
        f"GATE FAIL: single-hop query did not route to vector-only "
        f"(got: {context['route_taken']!r})"
    )
    print("\nGATE CHECK: route_taken starts with 'vector-only' -- PASS")


def main():
    load_dotenv()
    driver = db.get_driver()

    for i, query in enumerate(MULTI_HOP_QUERIES, start=1):
        run_multi_hop(driver, query, i)

    run_single_hop(driver)

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
