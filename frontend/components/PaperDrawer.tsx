"use client";

import type { SubgraphNode, SubgraphEdge } from "@/lib/api";

interface Props {
  node: SubgraphNode | null;
  edges: SubgraphEdge[];
  onClose: () => void;
}

function edgeLabel(e: SubgraphEdge, nodeId: string) {
  const dir = e.from === nodeId ? "→" : "←";
  const tier = e.source === "structured" ? "" : " (LLM-derived)";
  const other = e.from === nodeId ? e.to : e.from;
  return `${dir} ${e.type}${tier}  [${other}]`;
}

export default function PaperDrawer({ node, edges, onClose }: Props) {
  if (!node) return null;

  const nodeEdges = edges.filter((e) => e.from === node.openalex_id || e.to === node.openalex_id);
  const openAlexUrl = `https://openalex.org/works/${node.openalex_id}`;

  return (
    <>
      {/* backdrop */}
      <div
        onClick={onClose}
        style={{
          position: "fixed",
          inset: 0,
          background: "rgba(32,29,29,0.25)",
          zIndex: 40,
        }}
      />

      {/* drawer */}
      <div
        style={{
          position: "fixed",
          top: 0,
          right: 0,
          bottom: 0,
          width: "min(480px, 92vw)",
          backgroundColor: "var(--surface-card)",
          borderLeft: "1px solid var(--hairline-strong)",
          zIndex: 50,
          overflowY: "auto",
          padding: "32px 24px",
          display: "flex",
          flexDirection: "column",
          gap: "24px",
        }}
      >
        {/* close */}
        <button
          onClick={onClose}
          style={{
            alignSelf: "flex-end",
            background: "none",
            border: "none",
            cursor: "pointer",
            fontFamily: "inherit",
            fontSize: "16px",
            color: "var(--mute)",
          }}
        >
          [x] close
        </button>

        {/* title + year */}
        <div>
          <p style={{ fontSize: "14px", color: "var(--mute)", marginBottom: "4px" }}>
            {node.year ?? "year unknown"}
          </p>
          <h2 style={{ fontSize: "16px", fontWeight: 700, color: "var(--ink)", lineHeight: 1.5 }}>
            {node.title ?? node.openalex_id}
          </h2>
        </div>

        {/* role badge */}
        {node.role && (
          <div>
            <span className="badge-dark">{node.role}</span>
          </div>
        )}

        {/* abstract — note if absent */}
        <div>
          <p style={{ fontSize: "14px", fontWeight: 700, color: "var(--ink)", marginBottom: "8px" }}>
            abstract
          </p>
          <p style={{ fontSize: "14px", color: "var(--body-color)", lineHeight: 1.6 }}>
            {/* abstract is not in SubgraphNode — we only have what was returned in subgraph nodes */}
            [abstract-only in subgraph payload — full text available via OpenAlex]
          </p>
        </div>

        {/* edges in subgraph */}
        {nodeEdges.length > 0 && (
          <div>
            <p style={{ fontSize: "14px", fontWeight: 700, color: "var(--ink)", marginBottom: "8px" }}>
              edges in retrieved subgraph
            </p>
            <div style={{ display: "flex", flexDirection: "column", gap: "4px" }}>
              {nodeEdges.map((e, i) => (
                <p
                  key={i}
                  style={{
                    fontSize: "13px",
                    color: e.source === "structured" ? "var(--body-color)" : "var(--mute)",
                    fontStyle: e.source === "llm" ? "italic" : "normal",
                    padding: "4px 0",
                    borderBottom: "1px solid var(--hairline)",
                  }}
                >
                  {edgeLabel(e, node.openalex_id)}
                  {e.source === "llm" && (
                    <span style={{ color: "var(--warning)", marginLeft: "8px" }}>⚠ LLM-derived</span>
                  )}
                </p>
              ))}
            </div>
          </div>
        )}

        {/* external link */}
        <div>
          <a
            href={openAlexUrl}
            target="_blank"
            rel="noreferrer"
            style={{
              color: "var(--accent)",
              fontSize: "14px",
              textDecoration: "none",
              display: "block",
              marginBottom: "8px",
            }}
          >
            [↗] view on OpenAlex
          </a>
          <p style={{ fontSize: "12px", color: "var(--ash)" }}>{node.openalex_id}</p>
        </div>
      </div>
    </>
  );
}
