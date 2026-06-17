"""Query classifier: hop-type label + entity-mention extraction.

A single LLM call returns:
  - hop_type: "single-hop" | "multi-hop" | "comparative"
  - entities: free-text mentions of specific papers in the query

Uses primary (GROQ_API_KEY) and fallback (GROQ_API_KEY_2) Groq keys.
If both fail we degrade to single-hop/no-entities (vector search still
works) rather than returning a 500 to the user.
"""

import json
import os

import groq

from backend import rate_limiter

GROQ_MODEL = "llama-3.3-70b-versatile"

SYSTEM_PROMPT = """You are a query classifier for a research-paper citation graph assistant.

Classify the user's question into exactly one hop_type:
- "single-hop": answerable from the content (title/abstract/topic) of papers alone,
  no need to traverse citation relationships between specific named papers.
- "multi-hop": requires traversing citation relationships (cites / cited-by / paths)
  involving one or more specific named papers.
- "comparative": requires finding papers that relate to TWO OR MORE specific named
  papers at once (e.g. papers that cite both X and Y, or that bridge two named works).

Also extract "entities": a list of specific paper titles or names mentioned in the
query (e.g. "Attention Is All You Need"). Do NOT include general topics (e.g.
"graph neural networks") as entities -- only specific paper names. If no specific
paper is named, return an empty list.

Respond with JSON only: {"hop_type": "...", "entities": ["...", ...]}
"""


def _classify_with_groq(query: str) -> dict:
    rate_limiter.acquire("groq")
    client = groq.Groq(api_key=os.environ["GROQ_API_KEY"])
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": query},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    return json.loads(response.choices[0].message.content)


def _classify_with_groq2(query: str) -> dict:
    rate_limiter.acquire("groq2")
    client = groq.Groq(api_key=os.environ["GROQ_API_KEY_2"])
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user",   "content": query},
        ],
        response_format={"type": "json_object"},
        temperature=0,
    )
    return json.loads(response.choices[0].message.content)


def classify_query(query: str) -> dict:
    """Classify query using primary Groq key, falling back to secondary key.

    Degrades to single-hop / no entities if both keys fail so the
    pipeline can still serve vector-search results rather than a 500.
    """
    providers = [("groq", "GROQ_API_KEY", _classify_with_groq),
                 ("groq2", "GROQ_API_KEY_2", _classify_with_groq2)]

    for provider, key_var, fn in providers:
        if not os.environ.get(key_var, "").strip():
            continue
        try:
            result   = fn(query)
            hop_type = result.get("hop_type", "single-hop")
            if hop_type not in ("single-hop", "multi-hop", "comparative"):
                hop_type = "single-hop"
            entities = result.get("entities") or []
            if not isinstance(entities, list):
                entities = []
            print(f"  [classifier] provider={provider} hop_type={hop_type}")
            return {"hop_type": hop_type, "entities": [str(e) for e in entities]}
        except Exception as exc:
            print(f"  [classifier] {provider} failed: {type(exc).__name__}: {str(exc)[:80]}")

    # Both keys failed — degrade to vector search, never a 500
    print("  [classifier] both keys failed — defaulting to single-hop")
    return {"hop_type": "single-hop", "entities": []}
