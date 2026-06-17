"use client";

import { Suspense, useEffect, useState, useCallback } from "react";
import { useSearchParams, useRouter } from "next/navigation";
import dynamic from "next/dynamic";
import type { QueryResponse, SubgraphNode } from "@/lib/api";
import { runQuery } from "@/lib/api";
import PaperDrawer from "@/components/PaperDrawer";

const SubgraphPanel = dynamic(() => import("@/components/SubgraphPanel"), { ssr: false });

// ---- helpers ----------------------------------------------------------------

function routeClass(route: string): "graph" | "vector" | "hybrid" {
  if (route.startsWith("graph")) return "graph";
  if (route.startsWith("hybrid")) return "hybrid";
  return "vector";
}

function routeHint(route: string): string {
  if (route.includes("citation_lineage")) return "methodological lineage — graph traversal, no vector";
  if (route.includes("papers_citing_both")) return "bridge-papers join — graph traversal, no vector";
  if (route.includes("hybrid")) return "vector entry point + citation expansion";
  if (route.includes("single-hop")) return "simple lookup — vector search only, graph skipped";
  return "vector search";
}

// Parse "N. Title (year) [Wxxxxxxx]" list items from the LLM answer.
// IDs at line-end are used for drawer wiring; they are never shown to the user.
function parseListItem(line: string): { display: string; oid: string } | null {
  const m = line.match(/^(.+?)\s+\[(W\d+)\]\s*$/);
  if (!m) return null;
  const display = m[1]
    .replace(/^\d+\.\s+/, "")   // strip leading "N. "
    .replace(/^[-•*]\s+/, "")   // strip bullet
    .replace(/^["']|["']$/g, "") // strip surrounding quotes
    .trim();
  return { display, oid: m[2] };
}

function AnswerBody({
  text,
  onCiteClick,
}: {
  text: string;
  onCiteClick: (id: string) => void;
}) {
  const lines = text.trim().split("\n").map((l) => l.trim()).filter(Boolean);
  if (!lines.length) return null;

  // First line = lead sentence; strip any stray [W...] that shouldn't be there
  const lead = lines[0].replace(/\[(W\d+)\]/g, "").trim();

  // Remaining lines: try to parse as numbered list items
  const items: Array<{ display: string; oid: string }> = [];
  for (const line of lines.slice(1)) {
    const parsed = parseListItem(line);
    if (parsed) items.push(parsed);
  }

  if (items.length > 0) {
    return (
      <div>
        <p style={{ color: "var(--body-color)", lineHeight: 1.6, marginBottom: "16px", fontSize: "16px" }}>
          {lead}
        </p>
        <ol style={{ listStyle: "none", padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: "6px" }}>
          {items.map(({ display, oid }, i) => (
            <li key={oid} style={{ display: "flex", gap: "10px", alignItems: "baseline" }}>
              <span style={{ color: "var(--mute)", flexShrink: 0, minWidth: "20px", fontSize: "14px" }}>
                {i + 1}.
              </span>
              <button
                onClick={() => onCiteClick(oid)}
                style={{
                  background: "none",
                  border: "none",
                  cursor: "pointer",
                  fontFamily: "inherit",
                  fontSize: "16px",
                  color: "var(--accent)",
                  textAlign: "left",
                  padding: 0,
                  lineHeight: 1.5,
                  textDecoration: "underline",
                  textDecorationColor: "rgba(0,122,255,0.3)",
                  textUnderlineOffset: "2px",
                }}
              >
                {display}
              </button>
            </li>
          ))}
        </ol>
      </div>
    );
  }

  // Fallback: strip IDs and render plain text (for "no match" or unexpected format)
  const stripped = text.replace(/\[(W\d+)\]/g, "").trim();
  return (
    <p style={{ color: "var(--body-color)", lineHeight: 1.8, fontSize: "16px", whiteSpace: "pre-line" }}>
      {stripped}
    </p>
  );
}

// ---- inner component (uses useSearchParams) ---------------------------------

function AnswerInner() {
  const params = useSearchParams();
  const router = useRouter();
  const q = params.get("q") ?? "";

  const [result, setResult] = useState<QueryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [drawerNode, setDrawerNode] = useState<SubgraphNode | null>(null);

  useEffect(() => {
    if (!q) return;
    setLoading(true);
    setError(null);
    setResult(null);
    runQuery(q)
      .then(setResult)
      .catch((e: Error) => setError(e.message))
      .finally(() => setLoading(false));
  }, [q]);

  const handleNodeClick = useCallback((node: SubgraphNode) => {
    setDrawerNode(node);
  }, []);

  const handleCiteClick = useCallback(
    (id: string) => {
      const node = result?.subgraph.nodes.find((n) => n.openalex_id === id) ?? null;
      setDrawerNode(node);
    },
    [result]
  );

  if (!q) {
    return (
      <div className="col" style={{ paddingTop: "64px" }}>
        <button className="btn-secondary" onClick={() => router.push("/")}>← back</button>
      </div>
    );
  }

  if (loading) {
    return (
      <div className="col" style={{ paddingTop: "64px" }}>
        <div style={{ backgroundColor: "var(--surface-dark)", padding: "32px", marginBottom: "32px" }}>
          <div className="tui-prompt">
            <span style={{ color: "var(--on-dark-mute)" }}>$ </span>
            <span style={{ color: "var(--on-dark)" }}>papertrail query &quot;{q}&quot;</span>
          </div>
        </div>
        <p style={{ color: "var(--mute)", fontSize: "16px" }}>
          [~] classifying → resolving entities → retrieving → generating…
        </p>
      </div>
    );
  }

  if (error) {
    return (
      <div className="col" style={{ paddingTop: "64px" }}>
        <p style={{ color: "var(--danger)", marginBottom: "16px" }}>[!] error: {error}</p>
        <button className="btn-secondary" onClick={() => router.push("/")}>← back</button>
      </div>
    );
  }

  if (!result) return null;

  const rc = routeClass(result.route_taken);
  const routeBadgeColor =
    rc === "graph" ? "var(--success)" : rc === "hybrid" ? "var(--warning)" : "var(--mute)";

  return (
    <>
      <div className="col" style={{ paddingTop: "48px", paddingBottom: "96px" }}>

        {/* query header */}
        <div style={{ marginBottom: "32px" }}>
          <button
            onClick={() => router.push("/")}
            style={{
              background: "none", border: "none", cursor: "pointer",
              fontFamily: "inherit", fontSize: "14px", color: "var(--mute)",
              padding: 0, marginBottom: "16px", display: "block",
            }}
          >
            ← new query
          </button>
          <p style={{ fontSize: "14px", color: "var(--mute)", marginBottom: "4px" }}>query</p>
          <h1 style={{ fontSize: "16px", fontWeight: 700, color: "var(--ink)", lineHeight: 1.5 }}>
            {q}
          </h1>
        </div>

        {/* ── PANEL 1: ANSWER ─────────────────────────────────────────────── */}
        <div style={{ borderTop: "2px solid var(--ink)", paddingTop: "24px", paddingBottom: "32px", borderBottom: "1px solid var(--hairline)" }}>
          <p style={{ fontSize: "14px", fontWeight: 700, color: "var(--ink)", marginBottom: "16px" }}>
            [1] answer
          </p>

          {result.refused ? (
            result.refusal_reason === "llm_unavailable" ? (
              // LLM is down — show as a warning (not a corpus error)
              <div style={{ backgroundColor: "var(--surface-card)", padding: "16px", borderLeft: "3px solid var(--warning)" }}>
                <p style={{ fontSize: "14px", color: "var(--warning)", marginBottom: "8px" }}>
                  [~] language model temporarily unavailable
                </p>
                <p style={{ color: "var(--body-color)", fontSize: "14px" }}>
                  {result.answer}
                </p>
              </div>
            ) : (
              // Entity not found in corpus
              <div style={{ backgroundColor: "var(--surface-card)", padding: "16px", borderLeft: "3px solid var(--danger)" }}>
                <p style={{ fontSize: "14px", color: "var(--danger)", marginBottom: "8px" }}>
                  [!] paper not found in corpus
                </p>
                <p style={{ color: "var(--body-color)", fontSize: "14px", whiteSpace: "pre-line" }}>
                  {result.answer}
                </p>
              </div>
            )
          ) : (
            <AnswerBody text={result.answer} onCiteClick={handleCiteClick} />
          )}

          {result.dropped_citations.length > 0 && (
            <p style={{ fontSize: "12px", color: "var(--warning)", marginTop: "12px" }}>
              [!] {result.dropped_citations.length} hallucinated citation(s) stripped: {result.dropped_citations.join(", ")}
            </p>
          )}

          {result.citations.filter((c) => c.valid).length > 0 && (
            <div style={{ marginTop: "24px", paddingTop: "16px", borderTop: "1px solid var(--hairline)" }}>
              <p style={{ fontSize: "12px", color: "var(--mute)", marginBottom: "8px" }}>cited in this answer:</p>
              <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
                {result.citations.filter((c) => c.valid).map((c) => (
                  <button
                    key={c.openalex_id}
                    onClick={() => handleCiteClick(c.openalex_id)}
                    style={{
                      background: "none", border: "none", cursor: "pointer",
                      fontFamily: "inherit", textAlign: "left",
                      fontSize: "13px", color: "var(--accent)", padding: "2px 0",
                    }}
                  >
                    {c.title ?? c.openalex_id}
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Provider tag — reads from real response, never hardcoded */}
          {result.provider && result.provider !== "none" && (
            <p style={{
              fontSize: "12px",
              color: "var(--ash)",
              marginTop: "16px",
              paddingTop: "10px",
              borderTop: "1px solid var(--hairline)",
            }}>
              generated by{" "}
              <strong style={{ color: "var(--mute)", fontWeight: 500 }}>
                {result.provider === "groq" ? "Groq" : result.provider === "gemini" ? "Gemini" : result.provider}
              </strong>
              {result.provider_model ? ` · ${result.provider_model}` : ""}
            </p>
          )}
        </div>

        {/* ── PANEL 2: RETRIEVAL TRACE ────────────────────────────────────── */}
        <div style={{ paddingTop: "24px", paddingBottom: "32px", borderBottom: "1px solid var(--hairline)" }}>
          <p style={{ fontSize: "14px", fontWeight: 700, color: "var(--ink)", marginBottom: "16px" }}>
            [2] retrieval trace
          </p>

          <div style={{ display: "flex", alignItems: "center", gap: "12px", marginBottom: "16px" }}>
            <span className="badge-dark" style={{ borderLeft: `3px solid ${routeBadgeColor}` }}>
              {rc}
            </span>
            <span style={{ fontSize: "14px", color: "var(--mute)" }}>
              {routeHint(result.route_taken)}
            </span>
          </div>

          <div className="tui-prompt" style={{ marginBottom: "16px" }}>
            <span style={{ color: "var(--on-dark-mute)" }}>route: </span>
            <span style={{ color: "var(--on-dark)", wordBreak: "break-all" }}>{result.route_taken}</span>
          </div>

          {rc === "vector" && (
            <div style={{ backgroundColor: "var(--surface-soft)", padding: "12px 16px", borderLeft: "3px solid var(--mute)", fontSize: "14px", color: "var(--mute)" }}>
              [−] simple lookup — vector search only. The graph was not used for this query.
              For bridge-paper or lineage queries, try naming two specific papers.
            </div>
          )}

          <div style={{ marginTop: "16px" }}>
            <p style={{ fontSize: "13px", color: "var(--mute)" }}>
              hop_type:{" "}
              <strong style={{ color: "var(--body-color)" }}>{result.classification?.hop_type}</strong>
              {result.entities?.length > 0 && (
                <>
                  {" "}· entities:{" "}
                  {result.entities.map((e, i) => (
                    <span key={i}>
                      <strong style={{ color: e.in_corpus ? "var(--success)" : "var(--warning)" }}>
                        {e.query}
                      </strong>{" "}
                      <span style={{ color: "var(--ash)" }}>({e.in_corpus ? "in corpus" : e.status})</span>
                      {i < result.entities.length - 1 ? ", " : ""}
                    </span>
                  ))}
                </>
              )}
            </p>
            <p style={{ fontSize: "13px", color: "var(--mute)", marginTop: "4px" }}>
              nodes: {result.subgraph.nodes.length}
              {" "}· structured edges: {result.subgraph.edges.filter((e) => e.source === "structured").length}
              {" "}· LLM-derived edges: {result.subgraph.edges.filter((e) => e.source === "llm").length}
            </p>
          </div>
        </div>

        {/* ── PANEL 3: SUBGRAPH ───────────────────────────────────────────── */}
        <div style={{ paddingTop: "24px", paddingBottom: "32px" }}>
          <p style={{ fontSize: "14px", fontWeight: 700, color: "var(--ink)", marginBottom: "4px" }}>
            [3] subgraph — click a node to inspect the paper
          </p>
          <p style={{ fontSize: "13px", color: "var(--mute)", marginBottom: "16px" }}>
            solid lines = CITES (structured, confidence=1.0) · dashed = MENTIONS_METHOD (LLM-derived)
            <br />
            blue nodes = seed/anchor · dark = bridge paper · grey = neighbor
          </p>

          <SubgraphPanel subgraph={result.subgraph} onNodeClick={handleNodeClick} />
        </div>

      </div>

      <PaperDrawer
        node={drawerNode}
        edges={result.subgraph.edges}
        onClose={() => setDrawerNode(null)}
      />
    </>
  );
}

// ── page export — wraps inner in Suspense (required for useSearchParams) ──────

export default function AnswerPage() {
  return (
    <Suspense
      fallback={
        <div className="col" style={{ paddingTop: "64px" }}>
          <p style={{ color: "var(--mute)" }}>[~] loading…</p>
        </div>
      }
    >
      <AnswerInner />
    </Suspense>
  );
}
