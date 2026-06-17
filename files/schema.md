# PaperTrail — Schema & Dataflow

## 1. Graph data model (Neo4j property graph)

### Nodes
**`Paper`**
| property | type | source | reliability |
|---|---|---|---|
| `openalex_id` | string (PK) | OpenAlex | high |
| `title` | string | OpenAlex | high |
| `year` | int | OpenAlex | high |
| `abstract` | string | OpenAlex (reconstructed from inverted index) | high |
| `arxiv_id` | string \| null | OpenAlex/arXiv | medium |
| `has_fulltext` | bool | derived | high |
| `cited_by_count` | int | OpenAlex | high |
| `embedding` | float[] | local embedding model | high (deterministic) |

**`Author`**
| `openalex_id` | string (PK) | OpenAlex | high |
| `name` | string | OpenAlex | high |
| `orcid` | string \| null | OpenAlex | medium |

**`Method`** (a.k.a. Concept — LLM-extracted)
| `name` | string (PK, normalized lowercase) | LLM extraction | **low — flag as derived** |
| `canonical` | string | normalization step | low |

### Relationships
| edge | from → to | source | reliability |
|---|---|---|---|
| `CITES` | `Paper` → `Paper` | OpenAlex `referenced_works` / `cites` | **high (structured)** |
| `AUTHORED_BY` | `Paper` → `Author` | OpenAlex authorships | high |
| `MENTIONS_METHOD` | `Paper` → `Method` | LLM extraction over abstract/intro | **low (derived)** |
> **Reliability tiers are a first-class design constraint.** Structured edges (`CITES`, `AUTHORED_BY`) are trusted. Derived edges (`MENTIONS_METHOD`) carry a `source='llm'` and `confidence` property and are visually distinguished in the UI (dashed lines). The system must never present a derived edge with the same certainty as a citation edge.
>
> `CONTRASTS_WITH` (Critic/contradiction) edges were planned but cut — see `files/DECISIONS.md` §3.

### Vector index
- Native Neo4j vector index over `Paper.embedding` (cosine). One embedding per paper (title+abstract concatenated for MVP; chunk-level is a stretch).

## 2. Indexes / constraints
```cypher
CREATE CONSTRAINT paper_id IF NOT EXISTS FOR (p:Paper) REQUIRE p.openalex_id IS UNIQUE;
CREATE CONSTRAINT author_id IF NOT EXISTS FOR (a:Author) REQUIRE a.openalex_id IS UNIQUE;
CREATE CONSTRAINT method_name IF NOT EXISTS FOR (m:Method) REQUIRE m.name IS UNIQUE;
CREATE VECTOR INDEX paper_embedding IF NOT EXISTS
  FOR (p:Paper) ON (p.embedding)
  OPTIONS { indexConfig: { `vector.dimensions`: 384, `vector.similarity_function`: 'cosine' } };
-- 384 = all-MiniLM/bge-small. Match to your chosen model's dimension.
```

## 3. Example queries the graph enables (and vanilla RAG cannot)

**Cite-AND-cited-by (pure traversal, 100% reliable):**
```cypher
MATCH (x:Paper {openalex_id:$x})<-[:CITES]-(p:Paper)-[:CITES]->(y:Paper {openalex_id:$y})
RETURN p.title, p.year ORDER BY p.cited_by_count DESC;
```

**Bridge papers between two topics (centrality on a filtered subgraph):**
```cypher
MATCH (a:Method {name:$topicA})<-[:MENTIONS_METHOD]-(p:Paper)-[:MENTIONS_METHOD]->(b:Method {name:$topicB})
RETURN p.title, p.cited_by_count ORDER BY p.cited_by_count DESC LIMIT 10;
```

**Methodological lineage (multi-hop path):**
```cypher
MATCH path = (seed:Paper {openalex_id:$seed})<-[:CITES*1..3]-(descendant:Paper)
WHERE descendant.year > seed.year
RETURN path LIMIT 25;
```

## 4. Dataflow

### Ingestion (offline, CLI-driven)
```
SEED_WORK_ID
   │
   ▼
OpenAlex: fetch seed → references (referenced_works) → citers (cites:seed)
   │  (cache raw JSON to disk)
   ▼
Reconstruct abstracts from inverted index
   │
   ▼
For papers with arxiv_id: fetch + parse PDF (pymupdf) → full text   [best effort]
   │
   ▼
LLM (Groq): extract methods/concepts per paper  → Method nodes + MENTIONS_METHOD edges  [low-confidence tier]
   │
   ▼
Local embedding model: embed title+abstract → Paper.embedding
   │
   ▼
Write to Neo4j: Paper/Author/Method nodes, CITES/AUTHORED_BY/MENTIONS_METHOD edges, vector index
```

### Query (online)
```
query
  │
  ▼
Planner (Groq): classify single-hop | multi-hop | comparative  → choose strategy
  │
  ├─ vector-only → Neo4j vector index → top-k Paper nodes
  ├─ graph-only  → Cypher traversal (parameterized by entities resolved from query)
  └─ hybrid      → vector to find entry nodes, then expand via graph edges
  │
  ▼
Context assembler → {chunks, subgraph}
  │
  ▼
Answer generator (Groq primary key → fallback key) → answer + citations
  │
  ▼
Return {answer, route_taken, subgraph, confidence_flags}  → UI trace + graph panel
```

## 5. Entity resolution note (a real hard part — don't hand-wave)
Mapping a free-text query like "FlashAttention" to an `openalex_id` is non-trivial. MVP approach: OpenAlex search endpoint to resolve named papers to IDs, with a disambiguation step if multiple high-relevance hits. Document this as a known limitation rather than pretending it's solved.
