import type { Metadata } from "next";
import Link from "next/link";
import "./globals.css";

export const metadata: Metadata = {
  title: "PaperTrail",
  description: "Graph-augmented research-paper Q&A",
};

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="en">
      <body style={{ display: "flex", flexDirection: "column", minHeight: "100vh" }}>
        {/* primary-nav: canvas bg, 56px height, hairline bottom */}
        <nav
          style={{
            backgroundColor: "var(--canvas)",
            borderBottom: "1px solid var(--hairline)",
            height: "56px",
            display: "flex",
            alignItems: "center",
            flexShrink: 0,
          }}
        >
          <div
            className="col"
            style={{
              width: "100%",
              display: "flex",
              alignItems: "center",
              justifyContent: "space-between",
            }}
          >
            {/* ASCII wordmark */}
            <Link
              href="/"
              style={{
                color: "var(--ink)",
                textDecoration: "none",
                fontSize: "16px",
                fontWeight: 700,
                letterSpacing: "0.04em",
              }}
            >
              [PT] PaperTrail
            </Link>

            <div style={{ display: "flex", gap: "24px", alignItems: "center" }}>
              <Link
                href="/evals"
                style={{
                  color: "var(--mute)",
                  textDecoration: "none",
                  fontSize: "16px",
                  fontWeight: 500,
                }}
              >
                evals
              </Link>
              <a
                href="https://console.neo4j.io"
                target="_blank"
                rel="noreferrer"
                style={{
                  color: "var(--mute)",
                  textDecoration: "none",
                  fontSize: "16px",
                  fontWeight: 500,
                }}
              >
                graph ↗
              </a>
            </div>
          </div>
        </nav>

        <main style={{ flex: 1 }}>{children}</main>

        <footer style={{ borderTop: "1px solid var(--hairline)", padding: "16px 0" }}>
          <div className="col">
            <span style={{ color: "var(--mute)", fontSize: "14px" }}>
              500 papers · Neo4j Aura · Groq llama-3.3-70b · BAAI/bge-small-en-v1.5
            </span>
          </div>
        </footer>
      </body>
    </html>
  );
}
