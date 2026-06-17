"""Answer generation over the {chunks, subgraph, route_taken} context
produced by backend/planner.py.

Provider layer
--------------
Two Groq API keys are supported: primary (GROQ_API_KEY) and fallback
(GROQ_API_KEY_2).  On any failure the fallback key is tried automatically.
If both fail a RuntimeError("both-providers-failed: …") is raised; api.py
catches this and returns a clean user-facing message — raw provider errors
(which include org IDs and quota strings) never reach the frontend.

Context trimming
----------------
The answer prompt is capped at TOP_CONTEXT_PAPERS (~8) papers with
ABSTRACT_CHARS (~150) per abstract.  Anchor/seed nodes (the papers the query
named) are always included; remaining slots go to the highest-relevance chunks.
Relationships are filtered to edges where both endpoints are in the trimmed set.

Non-negotiable guards (rules.md #9)
------------------------------------
1. Entity-not-found: if all named entities are missing from the corpus, refuse
   with a plain explanation — no LLM call.
2. Citation validation: every [Wxxxxxxx] marker is checked against the papers
   actually shown in context; invalid markers are stripped and reported.
"""

import logging
import os
import re

import groq

from backend import rate_limiter

logger = logging.getLogger(__name__)

# ── Model names ───────────────────────────────────────────────────────────────
GROQ_MODEL = "llama-3.3-70b-versatile"

# ── Context budget ────────────────────────────────────────────────────────────
TOP_CONTEXT_PAPERS = 30   # covers all route maximums (papers_citing_both: 25+2, lineage: 25+1)
ABSTRACT_CHARS     = 150  # per-paper abstract budget (≈ 1–2 sentences)

CITATION_RE = re.compile(r"\[(W\d+)\]")

SYSTEM_PROMPT = """You are PaperTrail's answer generator. Answer using ONLY the \
papers listed under CONTEXT PAPERS below.

REQUIRED OUTPUT FORMAT — follow exactly, no exceptions:

Line 1: One lead sentence stating the result count. Use the RESULT PAPER COUNT \
provided in the message as the exact number — do not recount. No OpenAlex IDs \
in this line. Do NOT mention the queried / anchor papers themselves as results.

Lines 2+: A numbered list of result papers, one per line, in this EXACT form:
  N. Title (Year) [OpenAlexID]
  Example: 1. Highly accurate protein structure prediction with AlphaFold (2021) [W3177828909]

Additional rules:
- IDs appear ONLY at the END of each list item line, never in prose.
- Use ONLY IDs that appear in CONTEXT PAPERS. Never invent or guess an ID.
- Do NOT include anchor/query papers in the results list — they are the subject \
of the question, not the answer.
- End after the list. No trailing sentences like "as indicated by the context \
relationships" or "according to the provided relationships".
- If nothing matches: one sentence only — "No papers in this corpus match this query."
"""

# ── Provider callables ────────────────────────────────────────────────────────

def _call_groq(system_prompt: str, user_prompt: str) -> str:
    rate_limiter.acquire("groq")
    client = groq.Groq(api_key=os.environ["GROQ_API_KEY"])
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content


def _call_groq2(system_prompt: str, user_prompt: str) -> str:
    rate_limiter.acquire("groq2")
    client = groq.Groq(api_key=os.environ["GROQ_API_KEY_2"])
    response = client.chat.completions.create(
        model=GROQ_MODEL,
        messages=[
            {"role": "system", "content": system_prompt},
            {"role": "user",   "content": user_prompt},
        ],
        temperature=0.2,
    )
    return response.choices[0].message.content


_PROVIDER_FNS = {"groq": _call_groq, "groq2": _call_groq2}


def _generate_with_fallback(system_prompt: str, user_prompt: str) -> tuple[str, str]:
    """Try the primary Groq key, fall back to the secondary key on any error.

    Returns (answer_text, provider_name_used).
    Raises RuntimeError("both-providers-failed: …") if both fail — the caller
    is responsible for returning a clean user-facing message; raw provider
    errors must not reach the frontend.
    """
    errors: list[str] = []
    for provider, key_var in (("groq", "GROQ_API_KEY"), ("groq2", "GROQ_API_KEY_2")):
        fn = _PROVIDER_FNS[provider]
        if not os.environ.get(key_var, "").strip():
            errors.append(f"{provider}: {key_var} not set")
            continue
        try:
            text = fn(system_prompt, user_prompt)
            print(f"  [llm] provider={provider}")
            logger.info("[llm] served by %s", provider)
            return text, provider
        except Exception as exc:
            brief = f"{type(exc).__name__}: {str(exc)[:120]}"
            print(f"  [llm] {provider} failed: {brief}")
            logger.warning("[llm] %s failed: %s", provider, brief)
            errors.append(f"{provider}: {brief}")

    raise RuntimeError("both-providers-failed: " + " | ".join(errors))


# ── Context helpers ───────────────────────────────────────────────────────────

def _normalize_oid(oid: str) -> str:
    """Strip the OpenAlex URL prefix if present, returning the bare 'W...' id."""
    prefix = "https://openalex.org/"
    return oid[len(prefix):] if oid.startswith(prefix) else oid


def _entity_status_note(entity):
    if entity["status"] == "not_found":
        return f"\"{entity['query']}\" — no matching paper found on OpenAlex."
    if entity["status"] == "ambiguous":
        candidates = ", ".join(f"\"{c['title']}\" ({c['year']})" for c in entity["candidates"])
        return f"\"{entity['query']}\" — ambiguous: {candidates}."
    if entity["status"] == "resolved" and not entity["in_corpus"]:
        return (
            f"\"{entity['query']}\" — resolved to \"{entity['title']}\" on OpenAlex "
            f"but that paper is NOT in the current corpus."
        )
    return None


def _unresolved_entities(entities):
    return [e for e in entities if not (e["status"] == "resolved" and e["in_corpus"])]


def _collect_context_papers(chunks, subgraph) -> dict:
    """Merge chunks + subgraph nodes into {openalex_id: paper}, chunks win."""
    papers = {}
    for node in subgraph.get("nodes", []):
        oid = _normalize_oid(node["openalex_id"])
        papers[oid] = {
            "openalex_id": oid,
            "title": node.get("title"),
            "year": node.get("year"),
            "abstract": None,
            "relation": node.get("role"),
        }
    for chunk in chunks:
        oid = _normalize_oid(chunk["openalex_id"])
        existing = papers.get(oid, {})
        papers[oid] = {
            "openalex_id": oid,
            "title": chunk["title"],
            "year": chunk["year"],
            "abstract": chunk.get("abstract"),
            "relation": chunk.get("relation", existing.get("relation")),
        }
    return papers


def _trim_papers(papers: dict, top_n: int = TOP_CONTEXT_PAPERS) -> dict:
    """Select most relevant papers for the LLM context.

    Anchor/seed/entry papers (the named papers from the query) are always kept.
    Remaining slots are filled by the rest in insertion order, which already
    reflects relevance (cited_by_count for graph routes, similarity for vector).
    """
    must = {oid: p for oid, p in papers.items()
            if p.get("relation") in ("anchor", "seed", "entry")}
    others = [p for oid, p in papers.items() if oid not in must]

    budget = max(top_n - len(must), 4)   # always show at least 4 non-anchor papers
    result = dict(must)
    for p in others[:budget]:
        result[p["openalex_id"]] = p
    return result


def _format_context_papers(papers: dict) -> str:
    """Format selected papers with short (1–2 sentence) abstract snippets."""
    lines = []
    for p in papers.values():
        raw = (p["abstract"] or "").replace("\n", " ").strip()
        if raw:
            truncated = raw[:ABSTRACT_CHARS]
            if len(raw) > ABSTRACT_CHARS:
                last_period = truncated.rfind(".")
                if last_period > 60:
                    truncated = truncated[:last_period + 1]
                else:
                    truncated = truncated.rsplit(" ", 1)[0] + "…"
            abstract_part = f" — {truncated}"
        else:
            abstract_part = ""
        lines.append(
            f"- [{p['openalex_id']}] \"{p['title']}\" ({p['year']}){abstract_part}"
        )
    return "\n".join(lines) if lines else "(none)"


def _format_relationships(edges: list, selected_ids: set) -> str:
    """Format only edges where both endpoints are in the trimmed paper set."""
    relevant = [
        e for e in edges
        if _normalize_oid(e["from"]) in selected_ids
        and _normalize_oid(e["to"]) in selected_ids
    ]
    if not relevant:
        return "(none)"
    lines = []
    for e in relevant:
        tier = "structured" if e.get("source") == "structured" else "llm-derived"
        lines.append(
            f"- [{_normalize_oid(e['from'])}] {e['type']} [{_normalize_oid(e['to'])}] ({tier})"
        )
    return "\n".join(lines)


# ── Citation validation ───────────────────────────────────────────────────────

def _validate_citations(answer_text: str, valid_ids: set, papers: dict):
    """Normalize, validate, and deduplicate [Wxxxxxxx] citation markers.

    - Strips markers that reference papers not shown in context.
    - Deduplicates the citations index (first-seen wins) so the frontend
      never receives two entries with the same openalex_id.
    - Returns (cleaned_text, citations_list, dropped_list).
    """
    all_occurrences: list[dict] = []
    dropped: list[str] = []

    def _replace(match):
        oid = _normalize_oid(match.group(1))
        if oid in valid_ids:
            all_occurrences.append({"openalex_id": oid, "title": papers[oid]["title"], "valid": True})
            return f"[{oid}]"
        dropped.append(oid)
        all_occurrences.append({"openalex_id": oid, "title": None, "valid": False})
        return ""

    cleaned = CITATION_RE.sub(_replace, answer_text)

    seen: set[str] = set()
    citations: list[dict] = []
    for c in all_occurrences:
        if c["openalex_id"] not in seen:
            seen.add(c["openalex_id"])
            citations.append(c)

    return cleaned, citations, dropped


# ── Public entry point ────────────────────────────────────────────────────────

def generate_answer(driver, query: str, context: dict) -> dict:
    """Generate a grounded answer for `query` given a planner context dict.

    Returns {answer, citations, dropped_citations, route_taken, refused, provider}.
    """
    entities = context.get("entities", [])
    unresolved = _unresolved_entities(entities)

    # Guard 1: all named entities unresolvable → refuse without LLM call
    if entities and len(unresolved) == len(entities):
        notes = [_entity_status_note(e) for e in unresolved]
        notes = [n for n in notes if n]
        answer = (
            "I can't answer this — the paper(s) you named aren't in the current corpus:\n"
            + "\n".join(f"  - {n}" for n in notes)
            + "\nNo such paper in the current corpus, so I won't guess at a related answer."
        )
        return {
            "answer": answer,
            "citations": [],
            "dropped_citations": [],
            "route_taken": context["route_taken"],
            "refused": True,
            "refusal_reason": "entity_not_found",
            "provider": "none",
            "provider_model": "",
        }

    chunks   = context["chunks"]
    subgraph = context["subgraph"]

    all_papers = _collect_context_papers(chunks, subgraph)
    papers     = _trim_papers(all_papers)
    valid_ids  = set(papers.keys())

    caveats = ""
    if unresolved:
        notes = [_entity_status_note(e) for e in unresolved]
        notes = [n for n in notes if n]
        caveats = "CAVEATS:\n" + "\n".join(f"- {n}" for n in notes) + "\n\n"

    papers_block = _format_context_papers(papers)
    rels_block   = _format_relationships(subgraph.get("edges", []), valid_ids)

    # Count result papers (non-anchor) so the LLM uses the exact number in the lead.
    # Anchors are the queried papers themselves — they are excluded from the results list.
    result_count = sum(
        1 for p in papers.values()
        if p.get("relation") not in ("anchor", "seed", "entry")
    )
    count_hint = f"RESULT PAPER COUNT: {result_count}\n\n" if result_count > 0 else ""

    user_prompt = (
        f"QUESTION: {query}\n\n"
        f"{caveats}"
        f"{count_hint}"
        f"CONTEXT PAPERS:\n{papers_block}\n\n"
        f"CONTEXT RELATIONSHIPS:\n{rels_block}\n"
    )

    # Rough token estimate for monitoring
    total_chars = len(SYSTEM_PROMPT) + len(user_prompt)
    print(
        f"  [ctx] {len(papers)}/{len(all_papers)} papers  "
        f"{len(subgraph.get('edges', []))} edges  "
        f"~{total_chars // 4} tokens"
    )

    # Guard 2: citation validation happens inside _validate_citations
    raw_answer, provider = _generate_with_fallback(SYSTEM_PROMPT, user_prompt)
    cleaned_answer, citations, dropped = _validate_citations(raw_answer, valid_ids, papers)
    provider_model = GROQ_MODEL

    return {
        "answer": cleaned_answer,
        "citations": citations,
        "dropped_citations": dropped,
        "route_taken": context["route_taken"],
        "refused": False,
        "refusal_reason": None,
        "provider": provider,
        "provider_model": provider_model,
    }
