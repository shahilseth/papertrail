"""Phase 4 (secondary): LLM method/concept extraction -> Method nodes +
MENTIONS_METHOD edges, tagged source='llm' with a confidence score
(low-confidence tier per schema.md).

This is deliberately scoped to a sample of the corpus (highest cited_by_count
first) so it doesn't block the answer-generation gate. Results are cached to
disk so re-runs are cheap.

Run with: python -m ingestion.extract_methods
"""

import hashlib
import json
import os
import sys
from pathlib import Path

import groq
from dotenv import load_dotenv

from ingestion import neo4j_writer as writer
from backend import db

MODEL = "llama-3.3-70b-versatile"
SAMPLE_SIZE = 40
CACHE_DIR = Path(__file__).parent / "cache" / "methods"

SYSTEM_PROMPT = """You extract methods, models, and techniques from research paper \
titles/abstracts for a citation-graph knowledge base.

Given a paper's title and abstract, extract up to 5 specific methods, models, \
architectures, or techniques that are central to the paper (e.g. "transformer", \
"graph attention network", "residual connection", "beam search"). Use short, \
normalized, lowercase names (2-4 words). Skip generic terms like "deep learning" \
or "neural network" unless that IS the specific contribution.

Respond with JSON only: {"methods": ["name1", "name2", ...]}
If nothing specific can be extracted, return {"methods": []}.
"""

# Confidence is NOT self-reported by the LLM. It's a grounding signal: does the
# extracted name actually appear in the text it was extracted from?
#   1.0 -- the exact phrase appears verbatim in the source text
#   0.6 -- all words of the name appear in the text, just not as one phrase
#   0.3 -- the LLM inferred/paraphrased a concept not literally present
GROUNDED_EXACT = 1.0
GROUNDED_WORDS = 0.6
INFERRED = 0.3


def _grounding_confidence(name, source_text):
    text = source_text.lower()
    if name in text:
        return GROUNDED_EXACT
    words = name.split()
    if words and all(w in text for w in words):
        return GROUNDED_WORDS
    return INFERRED


def _cache_path(openalex_id):
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(openalex_id.encode()).hexdigest()
    return CACHE_DIR / f"{digest}.json"


def extract_methods(client, paper):
    """Return a list of normalized method-name strings for `paper` (cached)."""
    cache_path = _cache_path(paper["openalex_id"])
    if cache_path.exists():
        with open(cache_path) as f:
            cached = json.load(f)
        # Backward-compat with the old cache format (list of {name, confidence} dicts).
        return [m["name"] if isinstance(m, dict) else m for m in cached]

    text = paper["title"] or ""
    if paper["abstract"]:
        text += "\n\n" + paper["abstract"]

    response = client.chat.completions.create(
        model=MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": text[:2000]},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    result = json.loads(response.choices[0].message.content)
    methods = result.get("methods") or []
    if not isinstance(methods, list):
        methods = []

    cleaned = sorted({str(m).strip().lower() for m in methods if str(m).strip()})

    with open(cache_path, "w") as f:
        json.dump(cleaned, f)
    return cleaned


def main():
    load_dotenv()
    driver = db.get_driver()
    client = groq.Groq(api_key=os.environ["GROQ_API_KEY"])

    with driver.session() as session:
        papers = list(
            session.run(
                """
                MATCH (p:Paper)
                RETURN p.openalex_id AS openalex_id, p.title AS title, p.abstract AS abstract
                ORDER BY p.cited_by_count DESC
                LIMIT $limit
                """,
                limit=SAMPLE_SIZE,
            )
        )

    print(f"Extracting methods for {len(papers)} papers (top {SAMPLE_SIZE} by cited_by_count)...")

    edges = []
    for i, paper in enumerate(papers, start=1):
        names = extract_methods(client, paper)
        source_text = ((paper["title"] or "") + "\n\n" + (paper["abstract"] or "")).lower()
        for name in names:
            edges.append(
                {
                    "paper_id": paper["openalex_id"],
                    "method_name": name,
                    "canonical": name,
                    "confidence": _grounding_confidence(name, source_text),
                }
            )
        print(f"  [{i}/{len(papers)}] {paper['title']!r} -> {names}")

    print(f"\nWriting {len(edges)} MENTIONS_METHOD edges to Neo4j...")
    with driver.session() as session:
        if edges:
            session.execute_write(writer.write_methods, edges)

    counts = writer.get_method_counts(driver)
    print(f"\nMethod nodes:           {counts['methods']}")
    print(f"MENTIONS_METHOD edges:  {counts['mentions_method']}")

    driver.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
