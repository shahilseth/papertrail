"""Phase 4 gate: answer generation + citation validation + entity-not-found
refusal, plus a check that MENTIONS_METHOD edges are queryably distinct from
structured CITES/AUTHORED_BY edges.

Run with: python -m backend.phase4_gate
"""

import sys

from dotenv import load_dotenv

from backend import db
from backend.answer import generate_answer
from backend.planner import assemble_context

MULTI_HOP_QUERY = (
    "Which papers cite both 'Attention Is All You Need' and "
    "'Deep Residual Learning for Image Recognition'?"
)

SINGLE_HOP_QUERY = "What papers discuss graph neural networks for recommendation systems?"

NOT_IN_CORPUS_QUERY = (
    "How does FlashAttention relate to other efficient attention papers in this dataset?"
)


def run_query(driver, label, query):
    print(f"\n{'='*80}")
    print(f"{label}: {query}")
    print("=" * 80)

    context = assemble_context(driver, query)
    print(f"\nClassification: {context['classification']}")
    print(f"Entities: {context['entities']}")
    print(f"Route taken: {context['route_taken']}")
    print(f"Chunks: {len(context['chunks'])}, subgraph nodes: {len(context['subgraph']['nodes'])}, "
          f"subgraph edges: {len(context['subgraph']['edges'])}")

    result = generate_answer(driver, query, context)

    print(f"\n--- ANSWER (refused={result['refused']}) ---")
    print(result["answer"])

    if not result["refused"]:
        valid_ids = {n["openalex_id"] for n in context["subgraph"]["nodes"]} | {
            c["openalex_id"] for c in context["chunks"]
        }
        print("\n--- CITATION -> NODE MAPPING ---")
        if not result["citations"]:
            print("  (no citations emitted)")
        for c in result["citations"]:
            status = "VALID -> resolves to real node" if c["valid"] else "INVALID -> dropped"
            title = f" ({c['title']!r})" if c["title"] else ""
            print(f"  [{c['openalex_id']}]{title}: {status}")

        for c in result["citations"]:
            if c["valid"]:
                assert c["openalex_id"] in valid_ids, (
                    f"GATE FAIL: citation {c['openalex_id']} marked valid but not in "
                    f"retrieved context node set"
                )
        print("\nGATE CHECK: every citation marked 'valid' resolves to a real node "
              "in the retrieved context -- PASS")

        if result["dropped_citations"]:
            print(f"\nDropped (hallucinated) citations: {result['dropped_citations']}")
        else:
            print("\nNo hallucinated citations were emitted.")

    return result


def run_method_edge_check(driver):
    print(f"\n{'='*80}")
    print("GATE 4 -- MENTIONS_METHOD edges: source='llm' + confidence, distinct from structured edges")
    print("=" * 80)

    with driver.session() as session:
        samples = list(
            session.run(
                """
                MATCH (p:Paper)-[r:MENTIONS_METHOD]->(m:Method)
                RETURN p.title AS paper, m.name AS method, r.source AS source, r.confidence AS confidence
                ORDER BY r.confidence DESC
                LIMIT 5
                """
            )
        )
        cites_with_llm_source = session.run(
            "MATCH ()-[r:CITES]->() WHERE r.source = 'llm' RETURN count(r) AS c"
        ).single()["c"]
        cites_total = session.run("MATCH ()-[r:CITES]->() RETURN count(r) AS c").single()["c"]
        mentions_total = session.run(
            "MATCH ()-[r:MENTIONS_METHOD]->() RETURN count(r) AS c"
        ).single()["c"]
        mentions_llm = session.run(
            "MATCH ()-[r:MENTIONS_METHOD]->() WHERE r.source = 'llm' RETURN count(r) AS c"
        ).single()["c"]

    print("\nSample MENTIONS_METHOD edges (source='llm', confidence):")
    for s in samples:
        print(f"  - {s['paper']!r} --MENTIONS_METHOD--> {s['method']!r}  "
              f"(source={s['source']!r}, confidence={s['confidence']})")

    print(f"\nCITES edges total:                 {cites_total}")
    print(f"CITES edges with source='llm':     {cites_with_llm_source}  (should be 0 -- structured tier)")
    print(f"MENTIONS_METHOD edges total:       {mentions_total}")
    print(f"MENTIONS_METHOD edges source='llm': {mentions_llm}  (should == total -- derived tier)")

    assert cites_with_llm_source == 0, "GATE FAIL: structured CITES edges must never carry source='llm'"
    assert mentions_total > 0 and mentions_llm == mentions_total, (
        "GATE FAIL: all MENTIONS_METHOD edges must carry source='llm'"
    )
    print("\nGATE CHECK: structured (CITES) vs derived (MENTIONS_METHOD, source='llm', "
          "confidence) edges are queryably distinct -- PASS")


def main():
    load_dotenv()
    driver = db.get_driver()

    run_query(driver, "GATE 1 -- MULTI-HOP (graph route)", MULTI_HOP_QUERY)
    run_query(driver, "GATE 2 -- SINGLE-HOP (vector route, no subgraph)", SINGLE_HOP_QUERY)

    result = run_query(driver, "GATE 3 -- ENTITY NOT IN CORPUS", NOT_IN_CORPUS_QUERY)
    assert result["refused"], "GATE FAIL: query naming a paper not in corpus should be refused"
    assert not result["citations"], "GATE FAIL: refused answer must carry no citations"
    print("\nGATE CHECK: entity-not-in-corpus query was refused, no citations emitted -- PASS")

    run_method_edge_check(driver)

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
