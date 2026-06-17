# PaperTrail

A GraphRAG system that answers multi-hop research questions over academic papers by
combining vector search with a citation knowledge graph — answering questions vanilla
RAG structurally cannot.

**Thesis:** Relational questions about papers ("which papers cite both X and Y?",
"what is the citation lineage from Z?") have graph-traversal answers, not
chunk-similarity answers. A vector store has no notion of "cites". PaperTrail routes
structural queries to Cypher traversals and measures the difference.

![Landing Page](landing_page.jpeg)

---

## Eval results (20 queries, real numbers)

| Bucket            | PT recall | BL recall | PT correctness | BL correctness |
|-------------------|-----------|-----------|----------------|----------------|
| Single-hop (n=10) | 0.42      | 0.42      | 0.88           | 0.83           |
| Multi-hop  (n=10) | **1.00**  | **0.00**  | **0.95**       | **0.00**       |

Multi-hop: PaperTrail answered 10/10 with perfect recall. Vanilla RAG scored 0.00
recall on every multi-hop query — it cannot traverse citation edges because it has no
graph. Single-hop: both systems perform identically on recall (both use vector
search); PaperTrail edges slightly on LLM-judged correctness.

Correctness is LLM-judged (Groq llama-3.3-70b-versatile as judge), not
ground-truth labelled — treat it as directional signal. Full per-query breakdowns
and judge reasoning are in `evals/results.json`.

![Eval Scores](eval_scores.jpeg)

---

## What it does well

These queries return correct, complete results in the live system:

**1. Cite-both (comparative):**
> "Which papers cite both 'Attention Is All You Need' and
> 'Deep Residual Learning for Image Recognition'?"

→ Graph join returns 25 papers (AlphaFold, ViT, GNN survey, ...).
  Vector search returns 0 of 5 expected.

**2. Bridge query:**
> "Which papers cite both 'Attention Is All You Need' and
> 'An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale'?"

→ 25 papers bridging NLP and vision transformers. Vector search: 0 of 5.

**3. Citation lineage:**
> "What papers directly cite 'DistilBERT, a distilled version of BERT'?"

→ 17 papers via graph traversal. Vector search: 0 of 5.

![Retrieval and Knowledge Graph](retrival_and_knowledge_graph.jpeg)

---

## Architecture

```
User query
    │
    ▼
Query Classifier  (Groq llama-3.3-70b-versatile)
    │  single-hop | multi-hop | comparative
    │
    ├─ single-hop  → Neo4j vector index  (bge-small embeddings, top-k)
    ├─ multi-hop   → Cypher traversal    (citation_lineage, 2-hop)
    └─ comparative → Cypher join         (papers_citing_both)
    │
    ▼
Context assembler → {chunks, subgraph, route_taken}
    │
    ▼
Answer generator  (Groq primary key → Groq fallback key on any failure)
    │
    ▼
{answer, citations, route_taken, subgraph} → Next.js frontend
```

**LLM provider:** `llama-3.3-70b-versatile` via two Groq API keys from separate
organizations. Primary key is tried first (30 RPM). On any failure the fallback key
serves the request. Separate orgs = independent 100K token/day quotas — genuine
availability and quota resilience, not just auth failover.

**Storage:** Neo4j Aura — single store for both the citation graph (Cypher) and
vector search (native vector index). No cross-store sync.

**Embeddings:** `BAAI/bge-small-en-v1.5` (384-dim, local CPU). No embedding API,
no rate limits.

**Rate limiting:** Sliding-window limiter caps each Groq key at 30 RPM to match
the free-tier limit.

**Corpus:** ~500 papers — the citation neighborhood of *Attention Is All You Need*
(OpenAlex seed W2626778328). 500 Paper / 2296 Author / 1321 CITES /
138 MENTIONS_METHOD edges.

---

## Limitations & scope

- **~500-paper corpus.** Multi-hop queries only traverse papers already ingested.
  Papers outside this neighborhood return "not in corpus".
- **Abstract-level synthesis.** LLM context is title + abstract only. Deep
  cross-paper analysis is bounded by what abstracts contain. Full-text ingestion
  is roadmap.
- **No contradiction detection.** Phase 6 (Critic / `CONTRASTS_WITH` edges) was
  cut — LLM-derived contradiction signals without a measured accuracy benchmark
  would misrepresent confidence. See `files/DECISIONS.md`.
- **Single-hop recall cap.** Vector search returns top-5; recall on open-ended
  topic-listing questions is bounded by k=5. Both PaperTrail and baseline hit this
  ceiling identically.
- **LLM-judged correctness.** The 0.88/0.95 figures are a judge model's scores,
  not ground-truth labels.
- **Dual-key quota caveat.** If both Groq keys exhaust their daily budget the API
  returns a clean refused=True response with the subgraph still visible, but cannot
  generate new answers until the quota resets.

---

## Roadmap

- **Full-text ingestion** (arXiv PDFs → PyMuPDF): enables sentence-chunk synthesis
  and is a prerequisite for reliable contradiction detection.
- **Contradiction detection (Critic):** Re-enable once a hand-labeled accuracy
  benchmark shows the signal is reliable enough to surface as a feature.
- **Corpus expansion:** User-supplied seed papers, or a wider neighborhood.

---

## Tech stack

| Layer          | Choice                                              |
|----------------|-----------------------------------------------------|
| Backend        | Python 3.11 + FastAPI                               |
| Graph + vector | Neo4j Aura (Cypher + native vector index)           |
| Embeddings     | BAAI/bge-small-en-v1.5 (local, 384-dim)             |
| LLM            | Groq llama-3.3-70b-versatile (dual-key, 2 orgs)     |
| Data source    | OpenAlex REST API (no key required)                 |
| Frontend       | Next.js + Tailwind + react-force-graph-2d           |
| Deploy target  | Railway (backend) · Vercel (frontend) · Neo4j Aura  |

---

## Setup

### Prerequisites
- Python 3.11+, Node.js 18+
- Neo4j Aura Free instance — [console.neo4j.io](https://console.neo4j.io)
- Two Groq API keys — [console.groq.com/keys](https://console.groq.com/keys)
  (same account works for dev; separate orgs recommended for production quota resilience)

### 1. Environment
```bash
cp .env.example .env
```
Fill in `.env`:
```
GROQ_API_KEY=your_primary_groq_key
GROQ_API_KEY_2=fallback_groq_key_separate_org
NEO4J_URI=neo4j+s://xxxx.databases.neo4j.io
NEO4J_USER=neo4j
NEO4J_PASSWORD=...
OPENALEX_MAILTO=you@email.com
SEED_WORK_ID=W2626778328
```

### 2. Install dependencies
```bash
python3 -m venv .venv && source .venv/bin/activate
pip install -r ingestion/requirements.txt
cd frontend && npm install && cd ..
```

### 3. Ingest data (one-time, ~10–15 min)
```bash
python -m ingestion.healthcheck        # verify Neo4j + Groq reachable
python -m ingestion.ingest_citations   # ~500 papers from OpenAlex
python -m ingestion.embed_papers       # local bge-small embeddings
python -m ingestion.extract_methods    # LLM method extraction, cached
```

### 4. Run
```bash
# Backend (repo root, .venv active)
uvicorn backend.api:app --reload --port 8000

# Frontend (separate terminal)
cd frontend && npm run dev
# → http://localhost:3000
```

### 5. Run evals (optional, ~22 min)
```bash
python -m evals.run_eval
# Checkpoints to evals/results.json after every query
# 65s inter-query sleep to stay within Groq free-tier TPM limits
```
