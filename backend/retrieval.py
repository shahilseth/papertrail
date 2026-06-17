"""Three retrieval strategies over the Neo4j graph + vector index.

- vector_search:    top-k over the Neo4j vector index (paper_embedding). No graph.
- papers_citing_both / citation_lineage: parameterized Cypher traversals over
  the structured CITES edges. No vector.
- hybrid_expand:    vector finds entry node(s), then 1-hop CITES expansion.

Every edge returned in a subgraph carries `source` + `confidence` so callers
can keep the reliability tiers from schema.md distinct (CITES/AUTHORED_BY are
structured/high-confidence; this phase introduces no LLM-derived edges).
"""

from ingestion.embeddings import embed_texts

QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

PAPER_FIELDS = "p.openalex_id AS openalex_id, p.title AS title, p.year AS year, p.abstract AS abstract, p.cited_by_count AS cited_by_count"


def _paper_chunk(record, **extra):
    chunk = {
        "openalex_id": record["openalex_id"],
        "title": record["title"],
        "year": record["year"],
        "abstract": record["abstract"],
        "cited_by_count": record["cited_by_count"],
    }
    chunk.update(extra)
    return chunk


def vector_search(driver, query_text, top_k=5):
    """Top-k semantic search over Paper.embedding. Returns {chunks, subgraph}."""
    vector = embed_texts([QUERY_PREFIX + query_text])[0]
    with driver.session() as session:
        records = list(
            session.run(
                f"""
                CALL db.index.vector.queryNodes('paper_embedding', $top_k, $vector)
                YIELD node AS p, score
                RETURN {PAPER_FIELDS}, score
                """,
                top_k=top_k,
                vector=vector,
            )
        )

    chunks = [
        _paper_chunk(r, relation="vector_match", score=round(r["score"], 4))
        for r in records
    ]
    nodes = [
        {"openalex_id": c["openalex_id"], "title": c["title"], "year": c["year"], "type": "Paper"}
        for c in chunks
    ]
    return {"chunks": chunks, "subgraph": {"nodes": nodes, "edges": []}}


def papers_citing_both(driver, x_id, y_id, top_k=25):
    """Papers in the corpus that cite both x_id and y_id (graph-only join).

    This is the cite-AND-cited-by / bridge-papers pattern from schema.md --
    a relational join over CITES that a vector index cannot express.
    """
    with driver.session() as session:
        records = list(
            session.run(
                f"""
                MATCH (x:Paper {{openalex_id: $x}})<-[:CITES]-(p:Paper)-[:CITES]->(y:Paper {{openalex_id: $y}})
                RETURN {PAPER_FIELDS}
                ORDER BY p.cited_by_count DESC
                LIMIT $top_k
                """,
                x=x_id,
                y=y_id,
                top_k=top_k,
            )
        )
        anchors = list(
            session.run(
                f"MATCH (p:Paper) WHERE p.openalex_id IN [$x, $y] RETURN {PAPER_FIELDS}",
                x=x_id,
                y=y_id,
            )
        )

    chunks = [
        _paper_chunk(r, relation=f"cites_both:{x_id},{y_id}")
        for r in records
    ]

    nodes = [
        {"openalex_id": a["openalex_id"], "title": a["title"], "year": a["year"], "type": "Paper", "role": "anchor"}
        for a in anchors
    ]
    nodes += [
        {"openalex_id": c["openalex_id"], "title": c["title"], "year": c["year"], "type": "Paper", "role": "bridge"}
        for c in chunks
    ]
    edges = []
    for c in chunks:
        edges.append({"from": c["openalex_id"], "to": x_id, "type": "CITES", "source": "structured", "confidence": 1.0})
        edges.append({"from": c["openalex_id"], "to": y_id, "type": "CITES", "source": "structured", "confidence": 1.0})

    return {"chunks": chunks, "subgraph": {"nodes": nodes, "edges": edges}}


def citation_lineage(driver, seed_id, hops=2, top_k=25):
    """Papers reachable from seed_id via `hops` CITES traversal (seed <-CITES- ... ).

    Methodological-lineage pattern from schema.md: multi-hop path over
    structured CITES edges, no vector involved.
    """
    with driver.session() as session:
        records = list(
            session.run(
                f"""
                MATCH path = (seed:Paper {{openalex_id: $seed}})<-[:CITES*1..{hops}]-(descendant:Paper)
                WITH descendant AS p, min(length(path)) AS hop_distance
                RETURN {PAPER_FIELDS}, hop_distance
                ORDER BY hop_distance ASC, p.cited_by_count DESC
                LIMIT $top_k
                """,
                seed=seed_id,
                top_k=top_k,
            )
        )
        seed_record = session.run(
            f"MATCH (p:Paper {{openalex_id: $seed}}) RETURN {PAPER_FIELDS}", seed=seed_id
        ).single()

        edge_records = list(
            session.run(
                f"""
                MATCH path = (seed:Paper {{openalex_id: $seed}})<-[:CITES*1..{hops}]-(descendant:Paper)
                WHERE descendant.openalex_id IN $ids
                UNWIND range(0, size(nodes(path)) - 2) AS i
                WITH nodes(path)[i] AS a, nodes(path)[i+1] AS b
                RETURN DISTINCT a.openalex_id AS from_id, b.openalex_id AS to_id
                """,
                seed=seed_id,
                ids=[r["openalex_id"] for r in records],
            )
        )

    chunks = [
        _paper_chunk(r, relation=f"lineage_of:{seed_id}", hop_distance=r["hop_distance"])
        for r in records
    ]

    nodes = [{"openalex_id": seed_record["openalex_id"], "title": seed_record["title"], "year": seed_record["year"], "type": "Paper", "role": "seed"}]
    nodes += [
        {"openalex_id": c["openalex_id"], "title": c["title"], "year": c["year"], "type": "Paper", "role": "descendant"}
        for c in chunks
    ]
    # Path nodes run [seed, ..., descendant], but the CITES relationship runs
    # the other way (descendant -[:CITES]-> seed) -- flip from/to so the edge
    # reads "citer CITES cited", matching what's actually in the graph.
    edges = [
        {"from": e["to_id"], "to": e["from_id"], "type": "CITES", "source": "structured", "confidence": 1.0}
        for e in edge_records
    ]

    return {"chunks": chunks, "subgraph": {"nodes": nodes, "edges": edges}}


def hybrid_expand(driver, query_text, top_k_entry=3, expand_limit=10):
    """Vector search for entry node(s), then 1-hop CITES expansion from each.

    Combines a semantic entry point with structured graph context.
    """
    entry = vector_search(driver, query_text, top_k=top_k_entry)
    entry_ids = [c["openalex_id"] for c in entry["chunks"]]

    with driver.session() as session:
        records = list(
            session.run(
                f"""
                MATCH (seed:Paper)-[:CITES]-(neighbor:Paper)
                WHERE seed.openalex_id IN $ids
                RETURN seed.openalex_id AS seed_id, {PAPER_FIELDS.replace('p.', 'neighbor.')}
                ORDER BY neighbor.cited_by_count DESC
                LIMIT $limit
                """,
                ids=entry_ids,
                limit=expand_limit,
            )
        )

    chunks = list(entry["chunks"])
    for c in chunks:
        c["relation"] = "vector_entry"

    neighbor_chunks = [
        _paper_chunk(r, relation=f"cites_or_cited_by:{r['seed_id']}")
        for r in records
    ]
    chunks += neighbor_chunks

    nodes = list(entry["subgraph"]["nodes"])
    for n in nodes:
        n["role"] = "entry"
    seen = {n["openalex_id"] for n in nodes}
    edges = []
    for r in records:
        if r["openalex_id"] not in seen:
            nodes.append({"openalex_id": r["openalex_id"], "title": r["title"], "year": r["year"], "type": "Paper", "role": "expanded"})
            seen.add(r["openalex_id"])
        edges.append({"from": r["seed_id"], "to": r["openalex_id"], "type": "CITES", "source": "structured", "confidence": 1.0})

    return {"chunks": chunks, "subgraph": {"nodes": nodes, "edges": edges}}
