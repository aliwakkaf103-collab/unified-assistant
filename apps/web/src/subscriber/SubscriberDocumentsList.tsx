import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Badge, Button, Card, EmptyState, SkeletonList } from "../components/ui";
import { statusLabel } from "../i18n/statusLabel";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { Pager, SortableTh, useTableControls } from "./tableControls";
import { TagChips, TagEditor } from "./tags";

/** Build the document filter URL: text (filename or tag) and exact tag combine with AND on the server. */
export function documentSearchPath(q: string, tag: string): string {
  const params = new URLSearchParams();
  if (q.trim()) params.set("q", q.trim());
  if (tag) params.set("tag", tag);
  params.set("limit", "100");
  return `/document-search?${params.toString()}`;
}

/**
 * C04: subscriber's own documents list. Self-fetches /documents
 * (tenant-scoped on the API) and shows filename, type, size, processing
 * status and upload date.
 */
export function SubscriberDocumentsList() {
  const { t, lang } = useI18n();
  const [docs, setDocs] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [q, setQ] = useState("");
  const [tag, setTag] = useState("");
  const [allTags, setAllTags] = useState<{ tag: string; count: number }[]>([]);
  const [editingId, setEditingId] = useState<string | null>(null);
  // Debounced searches can resolve out of order; only the latest load may apply.
  const loadSeqRef = useRef(0);

  const load = useCallback(async () => {
    const seq = ++loadSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      const [res, tl] = await Promise.all([apiFetch<ApiList>(documentSearchPath(q, tag)), apiFetch<ApiList>("/document-tags")]);
      if (seq !== loadSeqRef.current) return;
      setDocs(res.items || []);
      setAllTags((tl.items || []) as unknown as { tag: string; count: number }[]);
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      setError(friendlyError(err));
    } finally {
      if (seq === loadSeqRef.current) setLoading(false);
    }
  }, [q, tag]);

  useEffect(() => {
    const id = window.setTimeout(() => void load(), q ? 250 : 0);
    return () => window.clearTimeout(id);
  }, [load, q]);

  const saveTags = async (id: string, next: string[]) => {
    setError(null);
    try {
      await apiFetch(`/documents/${encodeURIComponent(id)}/tags`, { method: "PUT", body: JSON.stringify({ tags: next }) });
      setEditingId(null);
      await load();
    } catch (err) {
      setError(friendlyError(err));
      throw err;
    }
  };

  const fmtSize = (bytes: unknown): string => {
    const n = Number(bytes);
    if (!Number.isFinite(n) || n < 0) return "";
    if (n < 1024) return `${n} B`;
    if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
    return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  };

  const statusTone = (status: string): "neutral" | "success" | "warning" | "danger" => {
    if (["ready", "processed", "indexed"].includes(status)) return "success";
    if (["failed", "error"].includes(status)) return "danger";
    if (["pending", "processing", "uploading"].includes(status)) return "warning";
    return "neutral";
  };

  const tc = useTableControls<Record<string, unknown>>(docs, {
    filename: (x) => String(x.filename || ""),
    mime_type: (x) => String(x.mime_type || ""),
    size_bytes: (x) => Number(x.size_bytes ?? 0),
    status: (x) => String(x.status || ""),
    created_at: (x) => String(x.created_at || ""),
  });

  return (
    <Card
      actions={
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {t("subRefresh")}
        </Button>
      }
    >
      {error && <p className="text-danger" role="alert">{error}</p>}
      <div className="contacts-filters">
        <input className="input" type="search" dir="auto" aria-label={t("docsSearchLabel")} placeholder={t("docsSearchPlaceholder")} value={q} onChange={(e) => setQ(e.target.value)} />
        <select className="input" aria-label={t("docsTagFilter")} value={tag} onChange={(e) => setTag(e.target.value)}>
          <option value="">{t("docsAllTags")}</option>
          {allTags.map((x) => (
            <option key={x.tag} value={x.tag}>{x.tag} ({x.count})</option>
          ))}
        </select>
      </div>
      {docs.length === 0 && loading && <SkeletonList />}
      {docs.length === 0 && !loading && <EmptyState message={q || tag ? t("docsNoMatch") : t("subDocsEmpty")} />}
      {docs.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <SortableTh label={t("subDocsColName")} col="filename" controls={tc} />
              <SortableTh label={t("subDocsColType")} col="mime_type" controls={tc} />
              <SortableTh label={t("subDocsColSize")} col="size_bytes" controls={tc} />
              <SortableTh label={t("subDocsColStatus")} col="status" controls={tc} />
              <SortableTh label={t("subDocsColUploaded")} col="created_at" controls={tc} />
              <th scope="col">{t("subDocsColTags")}</th>
            </tr>
          </thead>
          <tbody>
            {tc.pageItems.map((doc) => (
              <tr key={String(doc.id)}>
                <td data-label={t("subDocsColName")} dir="auto">{String(doc.filename || "")}</td>
                <td data-label={t("subDocsColType")} dir="ltr">{String(doc.mime_type || "")}</td>
                <td data-label={t("subDocsColSize")}>{fmtSize(doc.size_bytes)}</td>
                <td data-label={t("subDocsColStatus")}>
                  <Badge tone={statusTone(String(doc.status || ""))}>{statusLabel(t, doc.status || "")}</Badge>
                </td>
                <td data-label={t("subDocsColUploaded")} dir="ltr">{formatDateTime(doc.created_at, lang)}</td>
                <td data-label={t("subDocsColTags")}>
                  {editingId === String(doc.id) ? (
                    <TagEditor idPrefix={`doc-${String(doc.id)}`} initial={(doc.tags as string[] | undefined) || []} onSave={(tags) => saveTags(String(doc.id), tags)} onCancel={() => setEditingId(null)} />
                  ) : (
                    <span style={{ display: "inline-flex", flexWrap: "wrap", gap: 6, alignItems: "center" }}>
                      <TagChips tags={(doc.tags as string[] | undefined) || []} />
                      <Button variant="secondary" aria-label={`${t("docsEditTags")}: ${String(doc.filename || "")}`} onClick={() => setEditingId(String(doc.id))}>{t("docsEditTags")}</Button>
                    </span>
                  )}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager controls={tc} />
    </Card>
  );
}
