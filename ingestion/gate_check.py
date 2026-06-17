"""Phase 1 gate: cite-AND-cited-by query for two hand-checkable papers,
plus total node/edge counts.

Run with: python -m ingestion.gate_check
"""

import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase

from ingestion import neo4j_writer as writer


CITE_AND_CITED_BY = """
MATCH (x:Paper {openalex_id: $x})<-[:CITES]-(p:Paper)-[:CITES]->(y:Paper {openalex_id: $y})
RETURN p.openalex_id AS openalex_id, p.title AS title, p.year AS year,
       p.cited_by_count AS cited_by_count
ORDER BY p.cited_by_count DESC
"""


def main():
    load_dotenv()

    seed_id = os.environ["SEED_WORK_ID"]

    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
    )

    with driver.session() as session:
        seed = session.run(
            "MATCH (p:Paper {openalex_id: $id}) RETURN p.title AS title, p.year AS year",
            id=seed_id,
        ).single()
        if not seed:
            print(f"Seed paper {seed_id} not found in Neo4j. Run ingest_citations first.")
            return 1

        # Pick the most-cited reference of the seed as the second hand-checkable paper.
        candidate = session.run(
            """
            MATCH (x:Paper {openalex_id: $id})-[:CITES]->(y:Paper)
            RETURN y.openalex_id AS openalex_id, y.title AS title, y.year AS year,
                   y.cited_by_count AS cited_by_count
            ORDER BY y.cited_by_count DESC
            LIMIT 1
            """,
            id=seed_id,
        ).single()

        if not candidate:
            print(f"Seed paper {seed_id} has no outgoing CITES edges in the corpus.")
            return 1

        y_id = candidate["openalex_id"]

        print("Paper X (seed):")
        print(f"  openalex_id = {seed_id}")
        print(f"  title       = {seed['title']!r}")
        print(f"  year        = {seed['year']}")
        print(f"  OpenAlex URL = https://openalex.org/{seed_id}")

        print("\nPaper Y (seed's most-cited reference):")
        print(f"  openalex_id = {y_id}")
        print(f"  title       = {candidate['title']!r}")
        print(f"  year        = {candidate['year']}")
        print(f"  cited_by_count = {candidate['cited_by_count']}")
        print(f"  OpenAlex URL = https://openalex.org/{y_id}")

        print(
            f"\nRunning cite-AND-cited-by query: "
            f"papers P in the corpus that cite BOTH X ({seed_id}) AND Y ({y_id})"
        )
        results = list(session.run(CITE_AND_CITED_BY, x=seed_id, y=y_id))

        if not results:
            print("  -> No papers in the corpus cite both X and Y.")
        else:
            print(f"  -> {len(results)} paper(s) cite both X and Y:\n")
            for r in results:
                print(
                    f"  - {r['title']!r} ({r['year']}), "
                    f"cited_by_count={r['cited_by_count']}, "
                    f"https://openalex.org/{r['openalex_id']}"
                )

    counts = writer.get_counts(driver)
    print("\nTotal node/edge counts:")
    print(f"  Paper nodes:        {counts['papers']}")
    print(f"  Author nodes:       {counts['authors']}")
    print(f"  CITES edges:        {counts['cites']}")
    print(f"  AUTHORED_BY edges:  {counts['authored_by']}")

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
