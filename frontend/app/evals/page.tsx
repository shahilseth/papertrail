"use client";

import { useEffect, useState } from "react";
import type { EvalsResponse, EvalResult } from "@/lib/api";
import { getEvals } from "@/lib/api";

function fmt(v: number | null | undefined) {
  if (v == null) return "n/a";
  return v.toFixed(2);
}

function ScoreCell({ v, isWin }: { v: number; isWin?: boolean }) {
  const color = isWin ? "var(--success)" : v === 0 ? "var(--danger)" : "var(--body-color)";
  return <span style={{ color, fontWeight: v === 1 ? 600 : 400 }}>{fmt(v)}</span>;
}

function ResultRow({ r }: { r: EvalResult }) {
  const ptWinsRecall = (r.papertrail.recall ?? 0) > (r.baseline.recall ?? 0);
  const ptWinsCorr = (r.papertrail.correctness ?? 0) > (r.baseline.correctness ?? 0);
  const marker = ptWinsRecall || ptWinsCorr ? "[x]" : "[-]";
  const markerColor = ptWinsRecall || ptWinsCorr ? "var(--success)" : "var(--mute)";

  return (
    <div
      style={{
        display: "grid",
        gridTemplateColumns: "32px 1fr 80px 80px 80px 80px",
        gap: "8px",
        alignItems: "start",
        padding: "10px 0",
        borderBottom: "1px solid var(--hairline)",
        fontSize: "14px",
      }}
    >
      <span style={{ color: markerColor, fontWeight: 600, paddingTop: "1px" }}>{marker}</span>
      <span style={{ color: "var(--body-color)", lineHeight: 1.4, wordBreak: "break-word" }}>
        {r.query.length > 90 ? r.query.slice(0, 90) + "…" : r.query}
        <br />
        <span style={{ fontSize: "12px", color: "var(--ash)" }}>{r.id}</span>
      </span>
      <ScoreCell v={r.papertrail.recall ?? 0} isWin={ptWinsRecall} />
      <ScoreCell v={r.baseline.recall ?? 0} />
      <ScoreCell v={r.papertrail.correctness ?? 0} isWin={ptWinsCorr} />
      <ScoreCell v={r.baseline.correctness ?? 0} />
    </div>
  );
}

function SectionTable({ title, results }: { title: string; results: EvalResult[] }) {
  const ptRecallAvg = results.reduce((s, r) => s + (r.papertrail.recall ?? 0), 0) / results.length;
  const blRecallAvg = results.reduce((s, r) => s + (r.baseline.recall ?? 0), 0) / results.length;
  const ptCorrAvg = results.reduce((s, r) => s + (r.papertrail.correctness ?? 0), 0) / results.length;
  const blCorrAvg = results.reduce((s, r) => s + (r.baseline.correctness ?? 0), 0) / results.length;

  return (
    <div style={{ marginBottom: "64px" }}>
      <h2 style={{ fontSize: "16px", fontWeight: 700, color: "var(--ink)", marginBottom: "16px" }}>
        {title}
      </h2>

      {/* column headers */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "32px 1fr 80px 80px 80px 80px",
          gap: "8px",
          padding: "8px 0",
          borderBottom: "1px solid var(--hairline-strong)",
          fontSize: "12px",
          color: "var(--mute)",
          fontWeight: 700,
        }}
      >
        <span />
        <span>query</span>
        <span>PT recall</span>
        <span>BL recall</span>
        <span>PT corr</span>
        <span>BL corr</span>
      </div>

      {results.map((r) => (
        <ResultRow key={r.id} r={r} />
      ))}

      {/* averages row */}
      <div
        style={{
          display: "grid",
          gridTemplateColumns: "32px 1fr 80px 80px 80px 80px",
          gap: "8px",
          padding: "10px 0",
          borderTop: "1px solid var(--hairline-strong)",
          fontSize: "14px",
          fontWeight: 700,
          marginTop: "4px",
        }}
      >
        <span />
        <span style={{ color: "var(--ink)" }}>AVG ({results.length} queries)</span>
        <ScoreCell v={ptRecallAvg} isWin={ptRecallAvg > blRecallAvg} />
        <ScoreCell v={blRecallAvg} />
        <ScoreCell v={ptCorrAvg} isWin={ptCorrAvg > blCorrAvg} />
        <ScoreCell v={blCorrAvg} />
      </div>
    </div>
  );
}

export default function EvalsPage() {
  const [data, setData] = useState<EvalsResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getEvals()
      .then(setData)
      .catch((e) => setError(e.message));
  }, []);

  if (error) {
    return (
      <div className="col" style={{ paddingTop: "64px" }}>
        <p style={{ color: "var(--danger)" }}>[!] {error}</p>
      </div>
    );
  }

  if (!data) {
    return (
      <div className="col" style={{ paddingTop: "64px" }}>
        <p style={{ color: "var(--mute)" }}>[~] loading eval results…</p>
      </div>
    );
  }

  const singleHop = data.results.filter((r) => r.bucket === "single-hop");
  const multiHop = data.results.filter((r) => r.bucket === "multi-hop");

  return (
    <div className="col" style={{ paddingTop: "64px", paddingBottom: "96px" }}>

      {/* dark hero panel */}
      <div
        style={{
          backgroundColor: "var(--surface-dark)",
          padding: "32px",
          marginBottom: "48px",
        }}
      >
        <h1 style={{ fontSize: "38px", fontWeight: 700, color: "var(--on-dark)", lineHeight: 1.5, marginBottom: "8px" }}>
          Eval results — 20 queries
        </h1>
        <p style={{ color: "var(--on-dark-mute)", fontSize: "16px" }}>
          PaperTrail (graph-augmented) vs vanilla-RAG baseline (vector-only).
          LLM-judge correctness via Groq llama-3.3-70b-versatile.
        </p>
      </div>

      {/* legend */}
      <div style={{ marginBottom: "32px", fontSize: "14px", color: "var(--mute)" }}>
        <p>[x] PaperTrail wins on recall or correctness</p>
        <p>[-] tie or baseline wins</p>
        <p style={{ marginTop: "8px" }}>
          PT = PaperTrail · BL = baseline (vector-only) · recall = fraction of expected papers retrieved
          · correctness = LLM-judged 0–1
        </p>
      </div>

      <div style={{ borderTop: "1px solid var(--hairline)", paddingTop: "48px" }}>
        <SectionTable title="SINGLE-HOP (10 queries)" results={singleHop} />
        <SectionTable title="MULTI-HOP (10 queries)" results={multiHop} />
      </div>

      {/* summary */}
      <div
        style={{
          backgroundColor: "var(--surface-card)",
          padding: "24px",
          borderLeft: "3px solid var(--accent)",
          marginTop: "16px",
        }}
      >
        <p style={{ fontSize: "16px", fontWeight: 700, color: "var(--ink)", marginBottom: "12px" }}>
          summary
        </p>
        <p style={{ fontSize: "14px", color: "var(--body-color)", lineHeight: 1.8 }}>
          Multi-hop: PT recall {fmt(data.summary["multi-hop"]?.papertrail.avg_recall)} vs BL {fmt(data.summary["multi-hop"]?.baseline.avg_recall)}
          &nbsp;·&nbsp;
          PT corr {fmt(data.summary["multi-hop"]?.papertrail.avg_correctness)} vs BL {fmt(data.summary["multi-hop"]?.baseline.avg_correctness)}
        </p>
        <p style={{ fontSize: "14px", color: "var(--body-color)", lineHeight: 1.8 }}>
          Single-hop: PT recall {fmt(data.summary["single-hop"]?.papertrail.avg_recall)} vs BL {fmt(data.summary["single-hop"]?.baseline.avg_recall)}
          &nbsp;·&nbsp;
          PT corr {fmt(data.summary["single-hop"]?.papertrail.avg_correctness)} vs BL {fmt(data.summary["single-hop"]?.baseline.avg_correctness)}
        </p>
        <p style={{ fontSize: "13px", color: "var(--mute)", marginTop: "12px" }}>
          [−] single-hop recall ties: both systems hit the same vector index.
          &nbsp;[x] multi-hop: graph routing eliminates baseline entirely on relational queries.
        </p>
      </div>
    </div>
  );
}
