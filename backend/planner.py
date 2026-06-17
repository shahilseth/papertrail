"""Retrieval planner/router: classify -> resolve entities -> pick a strategy.

Routing rules (this is the part that must NOT be theater -- see rules.md #10):
  - single-hop                                -> vector-only, graph untouched
  - comparative / multi-hop, >=2 entities
    resolved into the corpus                  -> graph-only join (papers_citing_both)
  - multi-hop, exactly 1 entity resolved
    into the corpus                           -> graph-only lineage (citation_lineage)
  - comparative / multi-hop, 0 entities
    resolved into the corpus                  -> hybrid (vector entry + CITES expansion)

`assemble_context` returns {chunks, subgraph, route_taken, classification, entities}.
"""

from backend import retrieval
from backend.classifier import classify_query
from backend.entity_resolution import resolve_entity

LINEAGE_HOPS = 2


def _resolve_entities(driver, entities):
    return [resolve_entity(name, driver) for name in entities]


def _in_corpus(resolved):
    return [r for r in resolved if r["status"] == "resolved" and r["in_corpus"]]


_OA_PREFIX = "https://openalex.org/"


def _normalize_oid(oid: str) -> str:
    """Strip the OpenAlex URL prefix, returning the bare 'W...' id."""
    return oid[len(_OA_PREFIX):] if oid.startswith(_OA_PREFIX) else oid


def _dedup_subgraph(subgraph):
    """Normalize openalex_ids to bare 'W...' form, then deduplicate.

    Deduplicates nodes by openalex_id and edges by (from, to, type).
    OpenAlex sometimes returns full-URL ids ('https://openalex.org/Wxx')
    instead of bare ids ('Wxx'); inconsistent formats would defeat a plain
    equality check and cause react-force-graph key collisions.
    First-seen wins so the highest-priority role/title is kept.
    """
    seen_node_ids: dict = {}
    for n in subgraph["nodes"]:
        n = dict(n)
        n["openalex_id"] = _normalize_oid(n["openalex_id"])
        oid = n["openalex_id"]
        if oid not in seen_node_ids:
            seen_node_ids[oid] = n

    seen_edge_keys: set = set()
    deduped_edges = []
    for e in subgraph["edges"]:
        e = dict(e)
        e["from"] = _normalize_oid(e["from"])
        e["to"]   = _normalize_oid(e["to"])
        key = (e["from"], e["to"], e["type"])
        if key not in seen_edge_keys:
            seen_edge_keys.add(key)
            deduped_edges.append(e)

    before = len(subgraph["nodes"])
    after  = len(seen_node_ids)
    if before != after:
        print(f"  [dedup] nodes {before} → {after}  edges {len(subgraph['edges'])} → {len(deduped_edges)}")

    return {"nodes": list(seen_node_ids.values()), "edges": deduped_edges}


def assemble_context(driver, query):
    classification = classify_query(query)
    hop_type = classification["hop_type"]
    resolved_entities = _resolve_entities(driver, classification["entities"])
    in_corpus = _in_corpus(resolved_entities)

    if hop_type == "single-hop":
        result = retrieval.vector_search(driver, query, top_k=5)
        route_taken = "vector-only (single-hop: graph skipped)"

    elif hop_type in ("multi-hop", "comparative") and len(in_corpus) >= 2:
        x, y = in_corpus[0], in_corpus[1]
        result = retrieval.papers_citing_both(driver, x["openalex_id"], y["openalex_id"])
        route_taken = (
            f"graph-only (papers_citing_both): "
            f"x={x['title']!r} ({x['openalex_id']}), y={y['title']!r} ({y['openalex_id']})"
        )

    elif hop_type == "multi-hop" and len(in_corpus) == 1:
        seed = in_corpus[0]
        result = retrieval.citation_lineage(driver, seed["openalex_id"], hops=LINEAGE_HOPS)
        route_taken = (
            f"graph-only (citation_lineage, hops={LINEAGE_HOPS}): "
            f"seed={seed['title']!r} ({seed['openalex_id']})"
        )

    elif hop_type in ("multi-hop", "comparative"):
        result = retrieval.hybrid_expand(driver, query)
        route_taken = "hybrid (vector entry -> CITES expansion: no entities resolved into corpus)"

    else:
        result = retrieval.vector_search(driver, query, top_k=5)
        route_taken = "vector-only (fallback)"

    return {
        "chunks": result["chunks"],
        "subgraph": _dedup_subgraph(result["subgraph"]),
        "route_taken": route_taken,
        "classification": classification,
        "entities": resolved_entities,
    }
