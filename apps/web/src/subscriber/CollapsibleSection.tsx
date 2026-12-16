import React, { useEffect, useState } from "react";

/**
 * One collapsible section of the مساحتي (My Space) page. The section renders
 * as a header row (title + optional one-line summary + chevron); tapping the
 * header expands the body inline, tapping again collapses it. All sections
 * start collapsed. Children mount lazily on first expand and stay mounted
 * afterwards, so panel state (search text, loaded data) survives a collapse.
 *
 * loadSummary is a cheap optional fetch for the header's one-line status
 * (item count, spend %, email). A failing summary fetch degrades to no
 * summary - the section itself still works.
 */
export function CollapsibleSection({
  title,
  loadSummary,
  children,
}: {
  title: string;
  loadSummary?: () => Promise<string>;
  children: React.ReactNode;
}) {
  const [expanded, setExpanded] = useState(false);
  const [mounted, setMounted] = useState(false);
  const [summary, setSummary] = useState<string | null>(null);

  useEffect(() => {
    if (!loadSummary) return;
    let alive = true;
    loadSummary()
      .then((text) => {
        if (alive) setSummary(text);
      })
      .catch(() => {
        if (alive) setSummary(null);
      });
    return () => {
      alive = false;
    };
  }, [loadSummary]);

  const toggle = () => {
    if (!expanded) setMounted(true);
    setExpanded((v) => !v);
  };

  return (
    <section className="sub-section" style={{ marginBottom: 8 }}>
      <button
        type="button"
        className="sub-section-header"
        aria-expanded={expanded}
        onClick={toggle}
        style={{
          display: "flex",
          width: "100%",
          alignItems: "center",
          gap: 10,
          padding: "12px 14px",
          background: "var(--surface)",
          border: "1px solid var(--border)",
          borderRadius: expanded ? "12px 12px 0 0" : 12,
          cursor: "pointer",
          font: "inherit",
          color: "var(--text)",
          textAlign: "start",
        }}
      >
        <span style={{ fontWeight: 600, flex: "0 1 auto" }}>{title}</span>
        {summary !== null && summary !== "" && (
          <span className="text-muted" style={{ flex: 1, fontSize: 13, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
            {summary}
          </span>
        )}
        <span aria-hidden style={{ marginInlineStart: summary ? 0 : "auto", transition: "transform 0.15s", transform: expanded ? "rotate(180deg)" : "none" }}>
          ▾
        </span>
      </button>
      {mounted && (
        <div
          className="sub-section-body"
          hidden={!expanded}
          style={{
            border: "1px solid var(--border)",
            borderTop: "none",
            borderRadius: "0 0 12px 12px",
            padding: 12,
            background: "var(--surface)",
          }}
        >
          {children}
        </div>
      )}
    </section>
  );
}
