"use client";

import { useEffect, useLayoutEffect, useRef, useState, useCallback, useMemo } from "react";
import type { Subgraph, SubgraphNode } from "@/lib/api";

// ── design.md color tokens ────────────────────────────────────────────────────
const ROLE_COLOR: Record<string, string> = {
  seed:       "#007aff", // accent blue
  anchor:     "#007aff",
  bridge:     "#201d1d", // ink
  descendant: "#424245", // body
  entry:      "#007aff",
  expanded:   "#9a9898", // ash
};
function roleColor(role?: string) {
  return ROLE_COLOR[role ?? ""] ?? "#646262"; // mute default
}

// ── ID helpers ────────────────────────────────────────────────────────────────
function normalizeOid(oid: string): string {
  const prefix = "https://openalex.org/";
  return oid.startsWith(prefix) ? oid.slice(prefix.length) : oid;
}

// ── Defensive dedup (belt-and-suspenders over backend dedup) ─────────────────
function dedupSubgraph(subgraph: Subgraph) {
  const nodeMap = new Map<string, SubgraphNode>();
  for (const n of subgraph.nodes) {
    const id = normalizeOid(n.openalex_id);
    if (!nodeMap.has(id)) nodeMap.set(id, { ...n, openalex_id: id });
  }
  const edgeSet = new Set<string>();
  const edges = subgraph.edges
    .map((e) => ({ ...e, from: normalizeOid(e.from), to: normalizeOid(e.to) }))
    .filter((e) => {
      const key = `${e.from}||${e.to}||${e.type}`;
      if (edgeSet.has(key)) return false;
      edgeSet.add(key);
      return true;
    });
  return { nodes: Array.from(nodeMap.values()), edges };
}

// ── Types used by GraphCanvas ─────────────────────────────────────────────────
type GNode = SubgraphNode & { id: string };
type GLink = { source: string; target: string; type: string; tier: string };

interface CanvasProps {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  ForceGraph: React.ComponentType<any>;
  graphData: { nodes: GNode[]; links: GLink[] };
  width: number;
  height: number;
  degree: Map<string, number>;
  onNodeClick: (node: SubgraphNode) => void;
  /** How many top-degree nodes to always label (0 = hover-only). */
  topNLabel: number;
}

// ── GraphCanvas ───────────────────────────────────────────────────────────────
// Declared outside SubgraphPanel so React doesn't treat it as a new component
// type on every render (avoids unmount/remount on every parent re-render).
function GraphCanvas({
  ForceGraph, graphData, width, height, degree, onNodeClick, topNLabel,
}: CanvasProps) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const graphRef = useRef<any>(null);
  const [hoveredId, setHoveredId] = useState<string | null>(null);

  // Top-N ids to always show labels for (fullscreen mode)
  const topNIds = useMemo(() => {
    if (topNLabel <= 0) return new Set<string>();
    return new Set(
      [...degree.entries()]
        .sort((a, b) => b[1] - a[1])
        .slice(0, topNLabel)
        .map(([id]) => id)
    );
  }, [degree, topNLabel]);

  // Configure d3 forces on mount / data change.
  // react-force-graph's canvas is centered at simulation (0,0) — don't override that.
  useEffect(() => {
    const g = graphRef.current;
    if (!g) return;
    const charge = g.d3Force("charge");
    if (charge) charge.strength(-300);
    const link = g.d3Force("link");
    if (link) link.distance(80);
    g.d3ReheatSimulation?.();
  }, [graphData.nodes.length, graphData.links.length]);

  // Zoom to fit when the simulation finishes — onEngineStop is exact, no guesswork.
  const handleEngineStop = useCallback(() => {
    graphRef.current?.zoomToFit?.(400, 32);
  }, []);

  const handleNodeClick = useCallback(
    (node: unknown) => onNodeClick(node as SubgraphNode),
    [onNodeClick]
  );
  const handleNodeHover = useCallback((node: unknown) => {
    setHoveredId(node ? (node as GNode).openalex_id : null);
    document.body.style.cursor = node ? "pointer" : "default";
  }, []);

  // Full custom node rendering — circle + progressive label
  const nodeCanvasObject = useCallback(
    (node: unknown, ctx: CanvasRenderingContext2D, globalScale: number) => {
      const nd = node as GNode & { x?: number; y?: number };
      if (nd.x == null || nd.y == null) return;

      const isHovered = nd.id === hoveredId;
      const isTopN    = topNIds.has(nd.id);
      const isAnchor  = nd.role === "seed" || nd.role === "anchor";
      const deg       = degree.get(nd.id) ?? 1;
      // Anchors always prominent; other nodes scale √degree, capped at 7px
      const radius    = isAnchor ? 8 : Math.max(3, Math.min(7, 2 + Math.sqrt(deg)));
      const color     = roleColor(nd.role);

      // ── circle ──
      ctx.beginPath();
      ctx.arc(nd.x, nd.y, radius, 0, 2 * Math.PI);
      ctx.fillStyle = color;
      ctx.fill();

      // ── hover ring ──
      if (isHovered) {
        ctx.beginPath();
        ctx.arc(nd.x, nd.y, radius + 3, 0, 2 * Math.PI);
        ctx.strokeStyle = color;
        ctx.lineWidth = 1.5 / globalScale;
        ctx.stroke();
      }

      // ── label: show on hover, or always for anchor/seed nodes ──
      // topNIds is now always empty (FULLSCREEN_TOP_N=0); anchors handle themselves.
      const showLabel = isHovered || isAnchor;
      if (!showLabel) return;

      const raw   = nd.title ?? nd.id;
      const label = raw.length > 32 ? raw.slice(0, 31) + "…" : raw;
      // Keep label a constant ~10px on screen by dividing by globalScale.
      // Clamp: never bigger than 10 canvas units (avoids explosion at tiny zoom).
      const fontSize = Math.min(10, 10 / globalScale);
      ctx.font = `${fontSize}px 'JetBrains Mono', 'IBM Plex Mono', monospace`;

      const tw = ctx.measureText(label).width;
      const lx = nd.x;
      const ly = nd.y + radius + 1.5 / globalScale;

      // Subtle backing rect
      ctx.fillStyle = "rgba(253,252,252,0.82)";
      ctx.fillRect(lx - tw / 2 - 2, ly, tw + 4, fontSize + 3);

      ctx.fillStyle  = isHovered ? "#201d1d" : isAnchor ? "#007aff" : "#646262";
      ctx.textAlign  = "center";
      ctx.textBaseline = "top";
      ctx.fillText(label, lx, ly + 1);
      ctx.textBaseline = "alphabetic";
    },
    [hoveredId, degree, topNIds]
  );

  // Custom link rendering: solid = CITES (structured), dashed = MENTIONS_METHOD (llm)
  const linkCanvasObject = useCallback(
    (link: unknown, ctx: CanvasRenderingContext2D) => {
      const lk = link as {
        source: { x?: number; y?: number };
        target: { x?: number; y?: number };
        tier: string;
      };
      const sx = lk.source.x ?? 0, sy = lk.source.y ?? 0;
      const tx = lk.target.x ?? 0, ty = lk.target.y ?? 0;
      if (sx === tx && sy === ty) return;

      ctx.beginPath();
      ctx.moveTo(sx, sy);
      ctx.lineTo(tx, ty);
      ctx.strokeStyle = lk.tier === "structured" ? "#302c2c" : "#9a9898";
      ctx.lineWidth   = lk.tier === "structured" ? 1.2 : 0.7;
      if (lk.tier === "llm") ctx.setLineDash([4, 4]);
      ctx.stroke();
      ctx.setLineDash([]);
    },
    []
  );

  return (
    <ForceGraph
      ref={graphRef}
      graphData={graphData}
      width={width}
      height={height}
      backgroundColor="#fdfcfc"
      nodeCanvasObject={nodeCanvasObject}
      nodeCanvasObjectMode={() => "replace"}
      linkCanvasObject={linkCanvasObject}
      linkCanvasObjectMode={() => "replace"}
      nodeId="id"
      onNodeClick={handleNodeClick}
      onNodeHover={handleNodeHover}
      onEngineStop={handleEngineStop}
      nodeLabel={(n: unknown) => {
        const nd = n as SubgraphNode;
        return nd.title ? `${nd.title} (${nd.year ?? "?"})` : nd.openalex_id;
      }}
      d3AlphaDecay={0.02}
      d3VelocityDecay={0.3}
      warmupTicks={30}
      cooldownTime={3000}
      linkDirectionalArrowLength={0}
    />
  );
}

// ── SubgraphPanel (public export) ─────────────────────────────────────────────

interface Props {
  subgraph: Subgraph;
  onNodeClick: (node: SubgraphNode) => void;
}

// How many nodes in windowed view (top by degree)
const WINDOWED_CAP = 15;
// How many top-degree nodes to always label in fullscreen
const FULLSCREEN_TOP_N = 0; // anchor/seed nodes always label themselves; no mass auto-labels

export default function SubgraphPanel({ subgraph, onNodeClick }: Props) {
  // eslint-disable-next-line @typescript-eslint/no-explicit-any
  const [ForceGraph, setForceGraph] = useState<React.ComponentType<any> | null>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const containerRef = useRef<HTMLDivElement>(null);
  const [panelWidth, setPanelWidth] = useState(640);
  const [winSize, setWinSize] = useState({ w: 1200, h: 700 });

  // Load browser-only lib once
  useEffect(() => {
    import("react-force-graph-2d").then((m) => setForceGraph(() => m.default));
  }, []);

  // Measure container width synchronously before first paint so the graph
  // canvas always gets the real container width on first render, not 640.
  // useLayoutEffect fires after DOM mutation but before the browser paints.
  useLayoutEffect(() => {
    const el = containerRef.current;
    if (!el) return;
    const measure = () => { if (el.clientWidth > 0) setPanelWidth(el.clientWidth); };
    measure();
    const ro = new ResizeObserver(measure);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Track window size for fullscreen canvas
  useEffect(() => {
    const update = () => setWinSize({ w: window.innerWidth, h: window.innerHeight });
    update();
    window.addEventListener("resize", update);
    return () => window.removeEventListener("resize", update);
  }, []);

  // Esc closes fullscreen
  useEffect(() => {
    if (!fullscreen) return;
    const handler = (e: KeyboardEvent) => {
      if (e.key === "Escape") setFullscreen(false);
    };
    document.addEventListener("keydown", handler);
    return () => document.removeEventListener("keydown", handler);
  }, [fullscreen]);

  // ── Build graph data ──────────────────────────────────────────────────────

  const { nodes: rawNodes, edges: rawEdges } = useMemo(
    () => dedupSubgraph(subgraph),
    [subgraph]
  );

  // Degree map over all edges
  const degree = useMemo(() => {
    const m = new Map<string, number>();
    for (const e of rawEdges) {
      m.set(e.from, (m.get(e.from) ?? 0) + 1);
      m.set(e.to,   (m.get(e.to)   ?? 0) + 1);
    }
    return m;
  }, [rawEdges]);

  // Full graph data (for fullscreen) — fresh objects; react-force-graph mutates them
  const allGraphData = useMemo<{ nodes: GNode[]; links: GLink[] }>(() => ({
    nodes: rawNodes.map((n) => ({ ...n, id: n.openalex_id })),
    links: rawEdges.map((e) => ({
      source: e.from, target: e.to, type: e.type, tier: e.source,
    })),
  }), [rawNodes, rawEdges]);

  // Windowed data — top WINDOWED_CAP nodes by degree + their interconnecting edges
  // Separate object from allGraphData so react-force-graph mutations don't cross.
  const windowedGraphData = useMemo<{ nodes: GNode[]; links: GLink[] }>(() => {
    const sorted = [...rawNodes].sort(
      (a, b) => (degree.get(b.openalex_id) ?? 0) - (degree.get(a.openalex_id) ?? 0)
    );
    const top = sorted.slice(0, WINDOWED_CAP);
    const topIds = new Set(top.map((n) => n.openalex_id));
    return {
      nodes: top.map((n) => ({ ...n, id: n.openalex_id })),
      links: rawEdges
        .filter((e) => topIds.has(e.from) && topIds.has(e.to))
        .map((e) => ({ source: e.from, target: e.to, type: e.type, tier: e.source })),
    };
  }, [rawNodes, rawEdges, degree]);

  // ── Render ────────────────────────────────────────────────────────────────

  if (!ForceGraph) {
    return (
      <div style={{ color: "var(--mute)", fontSize: "14px", padding: "24px 0" }}>
        loading graph…
      </div>
    );
  }

  if (rawNodes.length === 0) {
    return (
      <div style={{ color: "var(--mute)", fontSize: "14px", padding: "24px 0" }}>
        [−] no subgraph — vector-only route, no structured edges.
        Try a multi-hop query naming a specific paper.
      </div>
    );
  }

  const totalNodes = rawNodes.length;
  const windowedCount = windowedGraphData.nodes.length;
  const countNote =
    totalNodes > WINDOWED_CAP
      ? `top ${windowedCount} of ${totalNodes} nodes shown — expand for full graph`
      : `${totalNodes} nodes`;

  return (
    <div ref={containerRef} style={{ width: "100%", overflow: "hidden" }}>

      {/* ── legend + expand button ─────────────────────────────────────── */}
      <div style={{
        display: "flex", alignItems: "flex-start",
        justifyContent: "space-between", marginBottom: "12px",
      }}>
        <div style={{
          display: "flex", gap: "16px", fontSize: "12px",
          color: "var(--mute)", flexWrap: "wrap", lineHeight: 1.8,
        }}>
          <span><span style={{ color: "#007aff" }}>●</span> anchor/seed</span>
          <span><span style={{ color: "#201d1d" }}>●</span> bridge</span>
          <span><span style={{ color: "#9a9898" }}>●</span> neighbor</span>
          <span>— CITES &nbsp;·&nbsp; <span style={{ opacity: 0.55 }}>- - MENTIONS_METHOD</span></span>
          <span>size=degree · hover for label · {countNote}</span>
        </div>
        <button
          onClick={() => setFullscreen(true)}
          title="Expand to fullscreen (Esc to close)"
          style={{
            background: "none",
            border: "1px solid var(--hairline-strong)",
            borderRadius: "4px",
            cursor: "pointer",
            fontFamily: "inherit",
            fontSize: "12px",
            color: "var(--mute)",
            padding: "2px 10px",
            marginLeft: "12px",
            flexShrink: 0,
            whiteSpace: "nowrap",
          }}
        >
          [⤢] expand
        </button>
      </div>

      {/* ── windowed graph — unmounted while fullscreen is open so the two   */}
      {/* instances don't share mutated link objects ("node not found" error). */}
      <div style={{ border: "1px solid var(--hairline)", background: "#fdfcfc", minHeight: "420px" }}>
        {!fullscreen && (
          <GraphCanvas
            ForceGraph={ForceGraph}
            graphData={windowedGraphData}
            width={panelWidth}
            height={420}
            degree={degree}
            onNodeClick={onNodeClick}
            topNLabel={0}
          />
        )}
      </div>

      {/* ── fullscreen overlay ────────────────────────────────────────────── */}
      {fullscreen && (
        <div
          style={{
            position: "fixed",
            inset: 0,
            zIndex: 100,
            backgroundColor: "#fdfcfc",
            display: "flex",
            flexDirection: "column",
          }}
        >
          {/* header bar */}
          <div style={{
            display: "flex",
            alignItems: "center",
            justifyContent: "space-between",
            padding: "10px 24px",
            borderBottom: "1px solid var(--hairline)",
            flexShrink: 0,
            height: "48px",
          }}>
            <div style={{ display: "flex", gap: "16px", fontSize: "12px", color: "var(--mute)", flexWrap: "wrap" }}>
              <span><span style={{ color: "#007aff" }}>●</span> anchor/seed</span>
              <span><span style={{ color: "#201d1d" }}>●</span> bridge</span>
              <span><span style={{ color: "#9a9898" }}>●</span> neighbor</span>
              <span>— CITES &nbsp;·&nbsp; <span style={{ opacity: 0.55 }}>- - MENTIONS_METHOD</span></span>
              <span style={{ color: "var(--ink)", fontWeight: 600 }}>
                {totalNodes} nodes · anchor nodes labeled · hover for any
              </span>
            </div>
            <button
              onClick={() => setFullscreen(false)}
              title="Close (Esc)"
              style={{
                background: "var(--ink)",
                border: "none",
                borderRadius: "4px",
                cursor: "pointer",
                fontFamily: "inherit",
                fontSize: "14px",
                fontWeight: 500,
                color: "var(--canvas)",
                padding: "4px 16px",
                flexShrink: 0,
              }}
            >
              [x] close
            </button>
          </div>

          {/* full graph — clicking a node closes fullscreen then fires drawer */}
          <GraphCanvas
            ForceGraph={ForceGraph}
            graphData={allGraphData}
            width={winSize.w}
            height={winSize.h - 48}
            degree={degree}
            onNodeClick={(node) => {
              setFullscreen(false);
              onNodeClick(node);
            }}
            topNLabel={FULLSCREEN_TOP_N}
          />
        </div>
      )}
    </div>
  );
}
