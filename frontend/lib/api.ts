const API = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

export interface Citation {
  openalex_id: string;
  title: string | null;
  valid: boolean;
}

export interface SubgraphNode {
  openalex_id: string;
  title: string;
  year: number | null;
  type: string;
  role?: string;        // "seed" | "anchor" | "bridge" | "descendant" | "entry" | "expanded"
}

export interface SubgraphEdge {
  from: string;
  to: string;
  type: string;         // "CITES" | "MENTIONS_METHOD"
  source: string;       // "structured" | "llm"
  confidence: number;
}

export interface Subgraph {
  nodes: SubgraphNode[];
  edges: SubgraphEdge[];
}

export interface Entity {
  query: string;
  status: string;
  in_corpus?: boolean;
  openalex_id?: string;
  title?: string;
}

export interface QueryResponse {
  answer: string;
  citations: Citation[];
  dropped_citations: string[];
  route_taken: string;
  refused: boolean;
  subgraph: Subgraph;
  classification: { hop_type: string; entities: string[] };
  entities: Entity[];
  provider?: string;        // "groq" | "gemini" | "none"
  provider_model?: string;  // e.g. "llama-3.3-70b-versatile" or "gemini-2.0-flash"
  refusal_reason?: string | null; // "entity_not_found" | "llm_unavailable" | null
}

export interface EvalResult {
  id: string;
  bucket: string;
  query: string;
  expected_paper_ids: string[];
  papertrail: {
    route_taken: string;
    retrieved_paper_ids: string[];
    recall: number;
    answer: string;
    refused: boolean;
    correctness: number;
    correctness_reasoning: string;
  };
  baseline: {
    route_taken: string;
    retrieved_paper_ids: string[];
    recall: number;
    answer: string;
    refused: boolean;
    correctness: number;
    correctness_reasoning: string;
  };
}

export interface EvalsResponse {
  summary: {
    "single-hop": { papertrail: { avg_recall: number; avg_correctness: number }; baseline: { avg_recall: number; avg_correctness: number } };
    "multi-hop":  { papertrail: { avg_recall: number; avg_correctness: number }; baseline: { avg_recall: number; avg_correctness: number } };
  };
  results: EvalResult[];
}

export async function runQuery(query: string): Promise<QueryResponse> {
  const res = await fetch(`${API}/query`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query }),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail ?? "Query failed");
  }
  return res.json();
}

export async function getEvals(): Promise<EvalsResponse> {
  const res = await fetch(`${API}/evals`, { cache: "no-store" });
  if (!res.ok) throw new Error("Could not load evals");
  return res.json();
}
