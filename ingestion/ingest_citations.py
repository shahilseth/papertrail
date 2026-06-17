"""Phase 1: ingest the citation neighborhood around SEED_WORK_ID into Neo4j.

Run with: python -m ingestion.ingest_citations
"""

import os
import sys

from dotenv import load_dotenv
from neo4j import GraphDatabase

from ingestion import neo4j_writer as writer
from ingestion.abstracts import reconstruct_abstract
from ingestion.openalex_client import OpenAlexClient

CORPUS_CAP = 500


def short_id(openalex_url):
    return openalex_url.rstrip("/").split("/")[-1]


def extract_arxiv_id(work):
    for loc in work.get("locations") or []:
        source = loc.get("source") or {}
        if source.get("display_name") == "arXiv":
            url = loc.get("landing_page_url") or ""
            if "/abs/" in url:
                return url.split("/abs/")[-1]
    return None


def to_paper(work):
    return {
        "openalex_id": short_id(work["id"]),
        "title": work.get("title") or "",
        "year": work.get("publication_year"),
        "abstract": reconstruct_abstract(work.get("abstract_inverted_index")),
        "arxiv_id": extract_arxiv_id(work),
        "has_fulltext": False,
        "cited_by_count": work.get("cited_by_count", 0),
    }


def main():
    load_dotenv()

    seed_id = os.environ["SEED_WORK_ID"]
    mailto = os.environ["OPENALEX_MAILTO"]

    client = OpenAlexClient(mailto=mailto)
    driver = GraphDatabase.driver(
        os.environ["NEO4J_URI"],
        auth=(os.environ["NEO4J_USER"], os.environ["NEO4J_PASSWORD"]),
    )

    print(f"Fetching seed work {seed_id}...")
    seed = client.get_work(seed_id)
    print(f"  -> {seed.get('title')!r} ({seed.get('publication_year')})")

    ref_ids = [short_id(r) for r in seed.get("referenced_works", [])]
    print(f"Seed references {len(ref_ids)} works")

    print("Fetching reference works...")
    ref_works = client.get_works_by_ids(ref_ids) if ref_ids else []
    print(f"  -> fetched {len(ref_works)} reference works")

    remaining = max(CORPUS_CAP - 1 - len(ref_works), 0)
    print(f"Fetching up to {remaining} citers, sorted by cited_by_count desc...")
    citer_works = list(client.iter_citers(seed_id, remaining))
    print(f"  -> fetched {len(citer_works)} citer works")

    # Deduplicate the corpus by OpenAlex ID
    all_works = {}
    for work in [seed] + ref_works + citer_works:
        all_works[short_id(work["id"])] = work
    corpus_ids = set(all_works.keys())
    print(f"\nCorpus size (deduplicated): {len(all_works)} papers")

    print("Ensuring Neo4j constraints...")
    writer.ensure_constraints(driver)

    papers = [to_paper(w) for w in all_works.values()]

    authors_by_id = {}
    authored_edges = []
    cites_edges = []

    for work in all_works.values():
        paper_id = short_id(work["id"])

        for authorship in work.get("authorships", []):
            author = authorship.get("author") or {}
            author_url = author.get("id")
            if not author_url:
                continue
            author_id = short_id(author_url)
            authors_by_id[author_id] = {
                "openalex_id": author_id,
                "name": author.get("display_name"),
                "orcid": author.get("orcid"),
            }
            authored_edges.append({"paper_id": paper_id, "author_id": author_id})

        for ref in work.get("referenced_works", []):
            ref_id = short_id(ref)
            if ref_id in corpus_ids:
                cites_edges.append({"from_id": paper_id, "to_id": ref_id})

    authors = list(authors_by_id.values())

    print(
        f"Writing {len(papers)} Paper nodes, {len(authors)} Author nodes, "
        f"{len(authored_edges)} AUTHORED_BY edges, {len(cites_edges)} CITES edges..."
    )

    with driver.session() as session:
        session.execute_write(writer.write_papers, papers)
        session.execute_write(writer.write_authors, authors)
        session.execute_write(writer.write_authored_by, authored_edges)
        session.execute_write(writer.write_cites, cites_edges)

    counts = writer.get_counts(driver)
    print("\nNeo4j counts after ingestion:")
    print(f"  Paper nodes:        {counts['papers']}")
    print(f"  Author nodes:       {counts['authors']}")
    print(f"  CITES edges:        {counts['cites']}")
    print(f"  AUTHORED_BY edges:  {counts['authored_by']}")

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
