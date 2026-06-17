"""Entity resolution: map a free-text paper mention to an OpenAlex work id.

This is a known-hard part (see schema.md section 5). MVP approach: hit the
OpenAlex search endpoint and take the top-ranked result, unless a second
result scores close enough to the top that we can't confidently pick --
in that case we report the ambiguity instead of guessing.

A resolved id that doesn't exist in our Neo4j corpus is reported as such
(graph traversal can't use a paper we never ingested).
"""

import os

from ingestion.openalex_client import OpenAlexClient

# If the runner-up's relevance score is within this fraction of the top
# score, treat the match as ambiguous rather than guessing.
AMBIGUITY_RATIO = 0.9


def _client():
    return OpenAlexClient(mailto=os.environ["OPENALEX_MAILTO"])


def _in_corpus(driver, openalex_id):
    with driver.session() as session:
        record = session.run(
            "MATCH (p:Paper {openalex_id: $id}) RETURN p.title AS title, p.year AS year",
            id=openalex_id,
        ).single()
    return record


def resolve_entity(name, driver, client=None):
    """Resolve a free-text paper mention to an OpenAlex work, checking the corpus.

    Returns a dict:
      {
        "query": name,
        "status": "resolved" | "ambiguous" | "not_found",
        "openalex_id": str | None,
        "title": str | None,
        "in_corpus": bool,
        "candidates": [...]  # present if ambiguous
      }
    """
    client = client or _client()
    results = client.search_works(name, per_page=5)

    if not results:
        return {
            "query": name,
            "status": "not_found",
            "openalex_id": None,
            "title": None,
            "in_corpus": False,
            "candidates": [],
        }

    top = results[0]
    top_score = top.get("relevance_score") or 0

    if len(results) > 1:
        runner_up = results[1]
        runner_score = runner_up.get("relevance_score") or 0
        if top_score > 0 and runner_score / top_score >= AMBIGUITY_RATIO and (
            runner_up.get("id") != top.get("id")
        ):
            return {
                "query": name,
                "status": "ambiguous",
                "openalex_id": None,
                "title": None,
                "in_corpus": False,
                "candidates": [
                    {
                        "openalex_id": r["id"].rsplit("/", 1)[-1],
                        "title": r.get("display_name"),
                        "year": r.get("publication_year"),
                        "relevance_score": r.get("relevance_score"),
                    }
                    for r in results[:3]
                ],
            }

    openalex_id = top["id"].rsplit("/", 1)[-1]
    corpus_record = _in_corpus(driver, openalex_id)

    return {
        "query": name,
        "status": "resolved",
        "openalex_id": openalex_id,
        "title": top.get("display_name"),
        "in_corpus": corpus_record is not None,
        "candidates": [],
    }
