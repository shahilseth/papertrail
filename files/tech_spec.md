# PaperTrail — Technical Specification

## 1. Architecture overview
```
                    ┌─────────────────────────────────────┐
   User query ────▶ │  Query Planner / Router              │
                    │  classify: single-hop | multi-hop |  │
                    │  comparative                          │
                    └───────────────┬──────────────────────┘
                                    │ chooses strategy
              ┌─────────────────────┼─────────────────────┐
              ▼                     ▼                     ▼
      vector-only            graph traversal         hybrid
      (semantic)             (Cypher multi-hop)      (both)
              └─────────────────────┼─────────────────────┘
                                    ▼
                    ┌──────────────────────────────────────┐
                    │  Context assembler → subgraph+chunks  │
                    └───────────────┬──────────────────────┘
                                    ▼
                    ┌──────────────────────────────────────┐
                    │  Answer generator                     │
                    │  Groq primary key → fallback key      │
                    │  + citation validation + trace        │
                    └──────────────────────────────────────┘
```

Critic/contradiction layer (planned as Phase 6) was cut. See `files/DECISIONS.md` §3.

## 2. Tech stack

| Layer | Choice | Why |
|---|---|---|
| Backend | Python 3.11 + FastAPI | Your default; async, clean OpenAPI. |
| Graph + vector store | **Neo4j 5.x** (Cypher + native vector index) | Single store for both relationships and embeddings. Recognized GraphRAG signal; Cypher is auditable. |
| LLM (extraction + generation) | **Groq** `llama-3.3-70b-versatile` — dual keys from separate orgs | 30 RPM + 100K TPD per key; independent quotas = real resilience. Sliding-window rate limiter (30 RPM/key) in `backend/rate_limiter.py`. |
| Embeddings | **Local `BAAI/bge-small-en-v1.5`** (384-dim) | No embedding API, no rate limits, runs on CPU. Dimension must match the Neo4j vector index. |
| Citation/metadata data | **OpenAlex REST API** (no key) | Free, keyless, citations both directions, authors, abstracts. |
| Frontend | Next.js (App Router) + Tailwind | Standard. |
| Graph visualization | `react-force-graph-2d` | Force-directed subgraph in the explainability panel; solid=CITES, dashed=MENTIONS_METHOD. |
| Orchestration | Plain Python router | LangGraph evaluated and rejected — no complexity removed, only added. |
| Deploy — backend | Railway (Docker) | Your default. |
| Deploy — graph | **Neo4j Aura Free** tier (managed) | No infra to run. Note node/relationship caps → keep corpus bounded. Alt: Neo4j Docker on Railway. |
| Deploy — frontend | Vercel | Standard for Next.js. |

### Alternative stack (documented, not chosen)
If you prefer staying on Supabase: **Supabase (pgvector) for embeddings + Neo4j for the graph**, linked by a shared `paper_id`. Closer to your usual stack but two databases to keep in sync. Chosen approach (Neo4j-for-both) is simpler ops and a cleaner story. Decide before Phase 2; switching later is costly.

## 3. External APIs

### OpenAlex (primary data source — no key required)
- Incoming citations (papers citing X): `GET /works?filter=cites:{openalex_id}`
- Outgoing references: read `referenced_works` on the work object
- Author's other works: `GET /works?filter=author.id:{author_id}`
- Abstracts: returned as an **inverted index** — reconstruct to plain text before embedding.
- **Always send a `mailto` param** (e.g. `?mailto=you@email`) to enter the polite pool (10x rate limit). Add a courteous delay/backoff anyway.

### arXiv
- Metadata + PDF for full text where the work has an arXiv ID (cross-reference from OpenAlex). Parse PDF → text with `pymupdf`. Expect noise; full text is best-effort, abstracts are the reliable floor.

### Groq
- Chat completions for: method/concept extraction, query classification, and final
  answer generation. Model: `llama-3.3-70b-versatile` for all calls.
- Two API keys (`GROQ_API_KEY`, `GROQ_API_KEY_2`) from separate orgs. Primary key is
  tried first; on any failure the fallback key serves the request automatically.
- Rate limiter: 30 RPM sliding-window per key (`backend/rate_limiter.py`).

## 4. Authentication & authorization
This is a single-tenant demo, not a SaaS. Keep auth minimal and honest:
- **Secrets**: OpenAlex needs none; Groq API key and Neo4j credentials live in env vars (`.env` locally, Railway/Vercel secrets in prod). **Never commit secrets.**
- **App auth (optional)**: a single shared access token or HTTP basic auth in front of the API to prevent the public demo from burning your Groq quota. Do not build user accounts/OAuth for MVP — it adds surface area without demonstrating any GenAI skill. If you want to show auth competence, add it as a clearly-separate Phase, not in the core build.
- **Rate limiting**: a simple per-IP limiter (e.g. `slowapi`) on the query endpoint to protect the Groq quota.

## 5. Configuration / environment
```
GROQ_API_KEY=              # primary Groq key
GROQ_API_KEY_2=            # fallback Groq key (separate org for independent quota)
NEO4J_URI=
NEO4J_USER=
NEO4J_PASSWORD=
OPENALEX_MAILTO=
APP_ACCESS_TOKEN=          # optional shared token for the demo
EMBEDDING_MODEL=BAAI/bge-small-en-v1.5
SEED_WORK_ID=W2626778328   # Attention Is All You Need
```

## 6. Key engineering decisions (and the traps)
1. **The graph must be load-bearing.** Self-test: for any feature, ask "could metadata filtering on a vector store do this?" If yes, it does not justify the graph. The justified queries are joins/paths/centrality over citation edges.
2. **Keep the agent honest.** The Planner/Router earns the "agentic" label only because it changes behavior by query type (single-hop skips the graph). Plain Python router — LangGraph adds ceremony without changing behavior.
3. **Reliability tiers, made explicit in code and UI.** Citation edges = structured, high confidence. Method/concept edges = LLM-derived, lower confidence, surfaced with a confidence flag and dashed edges in the UI. Never blur the two.
4. **Bound the corpus.** Aura Free has limits and ingestion is the slow part. Cap the seed neighborhood (~500 papers) so the demo loads fast and stays within free tiers.
5. **Cache aggressively.** Cache OpenAlex responses and embeddings to disk during ingestion so re-runs are cheap and you don't hammer the API.
6. **Single LLM provider, dual keys.** Gemini was evaluated as a fallback provider but removed — 15 RPM free-tier was too low for two calls/query. Two Groq keys from separate orgs (independent quotas) provide real resilience without cross-provider complexity. See `files/DECISIONS.md` §4.
