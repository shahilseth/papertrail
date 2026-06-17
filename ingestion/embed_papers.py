"""Phase 2: embed title+abstract for every Paper and write Paper.embedding,
then create the native Neo4j vector index.

Run with: python -m ingestion.embed_papers
"""

import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase

from ingestion import neo4j_writer as writer
from ingestion.embeddings import embed_texts, embedding_dimension

BATCH_SIZE = 32


def paper_text(title, abstract):
    title = title or ""
    if abstract:
        return f"{title}\n\n{abstract}"
    return title


def main():
    load_dotenv()

    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
    )

    dim = embedding_dimension()
    print(f"Embedding model dimension: {dim}")

    with driver.session() as session:
        papers = list(
            session.run("MATCH (p:Paper) RETURN p.openalex_id AS id, p.title AS title, p.abstract AS abstract")
        )

    print(f"Embedding {len(papers)} papers (title+abstract, title-only if no abstract)...")

    for i in range(0, len(papers), BATCH_SIZE):
        batch = papers[i : i + BATCH_SIZE]
        texts = [paper_text(p["title"], p["abstract"]) for p in batch]
        vectors = embed_texts(texts, batch_size=BATCH_SIZE)
        embeddings = [
            {"openalex_id": p["id"], "embedding": vec} for p, vec in zip(batch, vectors)
        ]
        with driver.session() as session:
            session.execute_write(writer.write_embeddings, embeddings)
        print(f"  -> embedded {min(i + BATCH_SIZE, len(papers))}/{len(papers)}")

    print("\nCreating vector index (paper_embedding)...")
    writer.create_vector_index(driver, dim)

    counts = writer.get_embedding_counts(driver, dim)
    print("\nEmbedding counts:")
    print(f"  Total Paper nodes:        {counts['total']}")
    print(f"  With embedding (dim={dim}): {counts['with_embedding']}")
    print(f"  Without embedding:        {counts['without_embedding']}")

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
