import React, { useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { Badge, Button, Card, EmptyState, StateBanner } from "../components/ui";

export type Citation = { n: number; chunk_id: string; document_id: string; filename: string | null; page_number: number | null; section_title: string | null; text: string; truncated: boolean };

export function CitationItem({ c }: { c: Citation }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const id = `w8-cite-${c.chunk_id}`;
  const preview = c.text.length > 180 ? c.text.slice(0, 180).trimEnd() + "..." : c.text;
  return (
    <li className="w8-cite" data-testid="citation">
      <div>
        <Badge>[{c.n}]</Badge> <strong dir="auto">{c.filename || ""}</strong>
        {c.page_number ? <span className="muted-text small"> · {t("w8CtPage").replace("{n}", String(c.page_number))}</span> : null}
        {c.section_title ? <span className="muted-text small" dir="auto"> · {c.section_title}</span> : null}
      </div>
      <p id={id} dir="auto" className="w8-cite-text" data-open={open}>{open ? c.text : preview}</p>
      {c.text.length > 180 && (
        <button type="button" className="link-btn" aria-expanded={open} aria-controls={id} onClick={() => setOpen((v) => !v)}>{open ? t("w8CtHide") : t("w8CtShow")}</button>
      )}
      {open && c.truncated && <p className="muted-text small">{t("w8CtShortened")}</p>}
    </li>
  );
}

export function Citations({ projectId }: { projectId: string }) {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Citation[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(e: React.FormEvent) {
    e.preventDefault();
    if (!query.trim()) return;
    setError(null);
    try {
      const r = await apiFetch<{ items: Citation[] }>(`/knowledge/citations?query=${encodeURIComponent(query.trim())}`);
      setItems(r.items);
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  return (
    <Card title={t("w8CtTitle")} key={projectId}>
      <p className="muted-text small" dir="auto">{t("w8CtNote")}</p>
      {error && <StateBanner tone="error" message={error} />}
      <form onSubmit={run} style={{ display: "flex", gap: 8, marginBottom: 10 }}>
        <input className="input" aria-label={t("w8CtPlaceholder")} placeholder={t("w8CtPlaceholder")} maxLength={500} value={query} onChange={(e) => setQuery(e.target.value)} />
        <Button type="submit" disabled={!query.trim()}>{t("w8CtSearch")}</Button>
      </form>
      {items && items.length === 0 && <EmptyState message={t("w8CtNone")} />}
      {items && items.length > 0 && <ol className="w8-cite-list">{items.map((c) => <CitationItem key={c.chunk_id} c={c} />)}</ol>}
    </Card>
  );
}
