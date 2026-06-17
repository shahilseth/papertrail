"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

const CHIPS = [
  {
    label: "Bridge: Attention ∩ ResNet",
    query:
      "Which papers in this corpus cite both 'Attention Is All You Need' and 'Deep Residual Learning for Image Recognition'?",
    route: "graph · papers_citing_both",
  },
  {
    label: "Lineage: direct citers of AIAYN",
    query: "What papers directly cite 'Attention Is All You Need'?",
    route: "graph · citation_lineage",
  },
  {
    label: "Bridge: Attention ∩ ViT",
    query:
      "Which papers cite both 'Attention Is All You Need' and 'An Image is Worth 16x16 Words: Transformers for Image Recognition at Scale'?",
    route: "graph · papers_citing_both",
  },
  {
    label: "Corpus: BERT-based models",
    query: "What papers in this corpus discuss BERT-based language models?",
    route: "vector · single-hop",
  },
];

const EXPLAINER = [
  "[+] Multi-hop — bridge papers that cite two named works simultaneously",
  "[+] Lineage — everything in the corpus that cites a foundational paper",
  "[+] Corpus search — topic lookup over 500 papers (vector only)",
  "[-] NOT web search — answers come from the ingested 500-paper graph only",
];

export default function Home() {
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const router = useRouter();

  function submit(q: string) {
    const trimmed = q.trim();
    if (!trimmed) return;
    router.push(`/answer?q=${encodeURIComponent(trimmed)}`);
  }

  return (
    <div className="col" style={{ paddingTop: "96px", paddingBottom: "96px" }}>

      {/* hero dark panel */}
      <div
        style={{
          backgroundColor: "var(--surface-dark)",
          padding: "48px 32px",
          marginBottom: "64px",
        }}
      >
        <div className="tui-prompt" style={{ marginBottom: "16px", display: "inline-block" }}>
          <span style={{ color: "var(--on-dark-mute)" }}>$ </span>
          <span style={{ color: "var(--on-dark)" }}>papertrail query --graph</span>
        </div>
        <h1
          style={{
            fontSize: "38px",
            fontWeight: 700,
            lineHeight: 1.5,
            color: "var(--on-dark)",
            marginBottom: "12px",
          }}
        >
          Ask the citation graph.
        </h1>
        <p style={{ color: "var(--on-dark-mute)", fontSize: "16px", maxWidth: "600px" }}>
          Graph-augmented Q&amp;A over 500 research papers. Multi-hop queries use
          the structured citation graph — not just keyword search.
        </p>
      </div>

      {/* query input */}
      <div style={{ marginBottom: "24px" }}>
        <div style={{ display: "flex", gap: "8px" }}>
          <input
            className="input-field"
            type="text"
            placeholder="Which papers cite both 'Attention Is All You Need' and the ResNet paper?"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            onKeyDown={(e) => e.key === "Enter" && submit(query)}
            autoFocus
          />
          <button
            className="btn-primary"
            onClick={() => submit(query)}
            style={{ whiteSpace: "nowrap", flexShrink: 0 }}
          >
            run →
          </button>
        </div>
      </div>

      {/* example chips */}
      <div style={{ marginBottom: "64px" }}>
        <p style={{ fontSize: "14px", color: "var(--mute)", marginBottom: "12px" }}>
          example queries — all backed by real graph traversals:
        </p>
        <div style={{ display: "grid", gridTemplateColumns: "1fr 1fr", gap: "8px" }}>
          {CHIPS.map((c) => (
            <button key={c.query} className="chip" onClick={() => submit(c.query)}>
              <span style={{ color: "var(--mute)", marginRight: "6px", flexShrink: 0 }}>[+]</span>
              <span>
                <span style={{ fontWeight: 600, color: "var(--ink)", display: "block" }}>
                  {c.label}
                </span>
                <span style={{ color: "var(--ash)", fontSize: "12px" }}>{c.route}</span>
              </span>
            </button>
          ))}
        </div>
      </div>

      {/* what can I ask expander */}
      <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: "24px" }}>
        <button
          onClick={() => setOpen((v) => !v)}
          style={{
            background: "none",
            border: "none",
            cursor: "pointer",
            fontFamily: "inherit",
            fontSize: "16px",
            fontWeight: 700,
            color: "var(--ink)",
            display: "flex",
            alignItems: "center",
            gap: "8px",
            padding: 0,
          }}
        >
          <span style={{ minWidth: "12px" }}>{open ? "−" : "+"}</span>
          <span>What can I ask?</span>
        </button>

        {open && (
          <div style={{ marginTop: "16px" }}>
            {EXPLAINER.map((line) => (
              <p
                key={line}
                style={{
                  color: "var(--body-color)",
                  fontSize: "16px",
                  padding: "8px 0",
                  borderBottom: "1px solid var(--hairline)",
                }}
              >
                {line}
              </p>
            ))}
            <p style={{ color: "var(--mute)", fontSize: "14px", marginTop: "12px", lineHeight: 1.6 }}>
              Corpus: 500 papers seeded from &quot;Attention Is All You Need&quot; via OpenAlex.
              Single-hop queries use vector search only. Multi-hop queries use structured
              citation-graph traversals — the graph routes this system genuinely can answer.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
