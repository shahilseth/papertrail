"""Phase 2 gate: top-k semantic search over the Neo4j vector index.

Run with: python -m ingestion.semantic_search
"""

import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase

from ingestion.embeddings import embed_texts, embedding_dimension
from ingestion import neo4j_writer as writer

# BGE models recommend an instruction prefix on the query side for retrieval.
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "

GATE_QUERIES = [
    "transformer architectures for natural language processing",
    "graph neural networks",
    "image classification with convolutional neural networks",
]


def search(driver, query, top_k=5):
    vector = embed_texts([QUERY_PREFIX + query])[0]
    with driver.session() as session:
        results = session.run(
            """
            CALL db.index.vector.queryNodes('paper_embedding', $top_k, $vector)
            YIELD node, score
            RETURN node.title AS title, node.year AS year, score
            """,
            top_k=top_k,
            vector=vector,
        )
        return list(results)


def main():
    load_dotenv()

    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
    )

    dim = embedding_dimension()
    print(f"Embedding model dimension: {dim}")

    counts = writer.get_embedding_counts(driver, dim)
    print(f"Paper nodes: {counts['total']}")
    print(f"  with embedding (dim={dim}): {counts['with_embedding']}")
    print(f"  without embedding:         {counts['without_embedding']}")

    for query in GATE_QUERIES:
        print(f"\nQuery: {query!r}")
        results = search(driver, query, top_k=5)
        for r in results:
            print(f"  - {r['title']!r} ({r['year']})  score={r['score']:.4f}")

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
