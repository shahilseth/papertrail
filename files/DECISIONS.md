# PaperTrail — Key Engineering Decisions

Four choices that shaped the architecture, and why.

## 1. Neo4j for both graph and vector (not two separate stores)

The alternative was Supabase pgvector for embeddings + Neo4j for the graph, linked
by a shared `paper_id`. Neo4j-for-both eliminates cross-store sync and lets a single
Cypher query join vector similarity results with citation traversal in one step. The
tradeoff: Neo4j Aura Free has node/relationship caps, so the corpus must stay bounded
(~500 papers). That constraint is acceptable for a demo; the architectural simplicity
is worth it.

## 2. The planner routes by query type — single-hop skips the graph

The planner is only justified if it actually changes system behavior. Single-hop
queries (content lookup: "what does paper X say about Y?") route to vector-only — the
graph adds latency and can hurt accuracy by injecting irrelevant relational context.
Multi-hop and comparative queries route to graph-only or hybrid. The eval confirms
this routing is correct: single-hop recall is identical between PaperTrail and the
baseline (both hit the same vector-search ceiling), while multi-hop shows the gap
(1.00 vs 0.00 recall). An agent that routes everything the same way is theater.

## 3. Phase 6 (Critic / contradiction detection) was deliberately cut

The Critic would have flagged whether citing papers support or contradict a cited
claim, stored as `CONTRASTS_WITH` edges. It was cut because LLM-derived contradiction
signals — without a measured accuracy benchmark on a hand-labeled set — would present
noisy output as a trustworthy feature. The project rule: the experimental feature
ships with its measured accuracy or it doesn't ship. Full-text ingestion (not yet
built) is a prerequisite for reliable claim-level stance detection; abstract-level
text does not contain enough signal. The Critic stays on the roadmap.

## 4. Dual Groq keys (separate orgs) instead of a Gemini fallback

The initial design used Groq as primary and Gemini Flash as secondary. In practice,
Gemini's free tier (15 RPM) was too low for the app's two-calls-per-query pattern
(classifier + answer generator), causing constant 429 errors and making Gemini a
de-facto bottleneck rather than a safety net. Switching to two Groq keys from
separate organizations gives independent 100K token/day budgets and 30 RPM each —
genuine quota resilience from a single fast, consistent provider, without the latency
variance and cross-provider prompt-format complexity.
