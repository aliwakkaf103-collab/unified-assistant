import React, { useEffect, useRef, useState } from "react";
import { ATTACH_ACCEPT, precheckFile, resolveDocMime } from "../attachments/attachmentsApi";
import { UploadCancelledError, uploadDocumentWithProgress } from "../attachments/uploadWithProgress";
import { ApiClientError, apiFetch, ApiList, friendlyError, newIdempotencyKey } from "../api/client";
import { guardedSubmit } from "../components/guard";
import { Badge, Button, Card, ConfirmDialog, EmptyState, SkeletonList, StateBanner } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { statusLabel } from "../i18n/statusLabel";
import { useI18n } from "../i18n/I18nContext";
import { TranslationKey } from "../i18n/translations";

// Split out of KnowledgeAndGovernanceScreens so the Documents screen (upload code) loads as its own chunk.
const DOC_STATUS_KEYS: Record<string, TranslationKey> = {
  indexed: "docStatusIndexed", processing: "docStatusProcessing", failed: "docStatusFailed", queued: "docStatusQueued", uploaded: "docStatusQueued",
};

export function KnowledgeScreen({
  projectId,
  documents,
  onReload,
  loading = false,
}: {
  projectId: string;
  documents: Record<string, unknown>[];
  onReload: () => Promise<void>;
  loading?: boolean;
}) {
  const { t } = useI18n();
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [query, setQuery] = useState("");
  const [results, setResults] = useState<Record<string, unknown>[]>([]);
  const [deleteDocId, setDeleteDocId] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  // The action behind the latest failure, so the error banner's retry re-runs it:
  // the failed upload's File (no re-picking) or the failed search (query is kept).
  const [failedUpload, setFailedUpload] = useState<File | null>(null);
  const [searchFailed, setSearchFailed] = useState(false);
  // W28: live upload progress + a cancel handle for the in-flight upload.
  const [uploadProgress, setUploadProgress] = useState<{ name: string; pct: number } | null>(null);
  const uploadCancelRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    setResults([]);
    setQuery("");
    setDeleteDocId(null);
    setError(null);
    setFailedUpload(null);
    setSearchFailed(false);
    uploadCancelRef.current?.();
    setUploadProgress(null);
  }, [projectId]);

  async function uploadFile(file: File) {
    if (!projectId) return;
    setError(null);
    // Same checks as the chat attachment path: supported type (extension
    // fallback for empty browser MIME), not empty, within the 20 MB cap.
    if (!resolveDocMime(file)) {
      setFailedUpload(null);
      setError(t("attachmentUnsupported"));
      return;
    }
    const precheck = precheckFile(file, "document");
    if (precheck) {
      setFailedUpload(null);
      setError(t(precheck === "empty" ? "attachmentEmpty" : "attachmentTooLarge"));
      return;
    }
    try {
      setUploadProgress({ name: file.name, pct: 0 });
      const handle = uploadDocumentWithProgress(projectId, file, resolveDocMime(file) || file.type || "text/plain", (pct) => setUploadProgress({ name: file.name, pct }));
      uploadCancelRef.current = handle.cancel;
      await handle.promise;
      uploadCancelRef.current = null;
      setUploadProgress(null);
      setFailedUpload(null);
      setSearchFailed(false);
      await onReload();
    } catch (err) {
      uploadCancelRef.current = null;
      setUploadProgress(null);
      if (err instanceof UploadCancelledError) return; // user cancelled: no error banner, no failedUpload retry
      setFailedUpload(file);
      setSearchFailed(false);
      setError(friendlyError(err));
    }
  }

  async function handleFileUpload(e: React.ChangeEvent<HTMLInputElement>) {
    const input = e.target;
    const file = input.files?.[0];
    if (!file || !projectId) return;
    // Reset so picking the same file again (after a failure or a delete) fires onChange.
    input.value = "";
    await uploadFile(file);
  }

  async function runSearch() {
    if (!projectId) return;
    setError(null);
    try {
      const res = await apiFetch<ApiList>(`/knowledge/search?query=${encodeURIComponent(query)}&project_id=${encodeURIComponent(projectId)}`);
      setResults(res.items);
      setSearchFailed(false);
    } catch (err) {
      // The query text stays in the input, so retry re-runs the same search.
      setSearchFailed(true);
      setFailedUpload(null);
      setError(friendlyError(err));
    }
  }

  async function handleSearch(e: React.FormEvent) {
    e.preventDefault();
    await runSearch();
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {error && <StateBanner tone="error" message={error} onRetry={failedUpload ? () => void uploadFile(failedUpload) : searchFailed ? () => void runSearch() : undefined} retryLabel={failedUpload || searchFailed ? t("retry") : undefined} />}
      {!projectId && <StateBanner tone="info" message={t("selectProjectFirst")} />}
      <Card title={t("navKnowledge")}>
        <div style={{ marginBottom: 14 }}>
          <label style={{ display: "block", marginBottom: 6 }}>{t("uploadDocTitle")}</label>
          <input ref={fileInputRef} className="sr-only" tabIndex={-1} type="file" aria-label={t("uploadDocTitle")} accept={ATTACH_ACCEPT} onChange={handleFileUpload} disabled={!projectId} />
          <Button type="button" variant="secondary" disabled={!projectId} onClick={() => fileInputRef.current?.click()}>{t("chooseFileBtn")}</Button>
          <p className="muted-text small" dir="auto" style={{ marginTop: 6 }}>{t("uploadDocFormats")}</p>
          {uploadProgress && (
            <div role="status" style={{ display: "flex", alignItems: "center", gap: 8, marginTop: 8 }}>
              <span dir="auto">{t("uploadingFile").replace("{name}", uploadProgress.name)}</span>
              <progress value={uploadProgress.pct} max={100} style={{ flex: "1 1 120px" }} />
              <span>{uploadProgress.pct}%</span>
              <Button type="button" variant="secondary" className="btn-mini" onClick={() => uploadCancelRef.current?.()}>{t("cancel")}</Button>
            </div>
          )}
        </div>
        <form onSubmit={guardedSubmit("kg:handleSearch:2", handleSearch)} style={{ display: "flex", gap: 8, marginBottom: 14 }}>
          <input className="input" aria-label={t("search")} value={query} onChange={(e) => setQuery(e.target.value)} placeholder={t("search")} disabled={!projectId} />
          <Button type="submit" disabled={!projectId}>{t("search")}</Button>
        </form>
        {results.map((r, idx) => (
          // Prefer a stable id so re-ordered results do not remount; index is only a last resort.
          <div key={String(r.document_id ?? r.id ?? r.filename ?? r.subject ?? idx)} style={{ background: "var(--bg-elevated)", padding: 10, borderRadius: 8, marginBottom: 8 }}>
            <Badge>{String(r.source_type) === "document" ? t("sourceDoc") : String(r.source_type) === "memory" ? t("sourceMemory") : String(r.source_type)}</Badge> <Badge tone="warning">{t("untrustedBadge")}</Badge>
            <strong style={{ marginInlineStart: 8 }} dir="auto">{String(r.filename || r.subject || "")}</strong>
            <div style={{ color: "var(--text-secondary)", fontSize: 13 }} dir="auto">{String(r.snippet)}</div>
          </div>
        ))}
        {documents.length === 0 && loading && <SkeletonList />}
        {documents.length === 0 && !loading && <EmptyState message={t("emptyDocuments")} actionLabel={t("chooseFileBtn")} actionDisabled={!projectId} onAction={() => fileInputRef.current?.click()} />}
        {documents.map((d) => (
          <div key={String(d.id)} style={{ display: "flex", flexWrap: "wrap", justifyContent: "space-between", alignItems: "center", gap: 8, padding: 10, borderBottom: "1px solid var(--border-subtle)" }}>
            <span style={{ minWidth: 0, overflowWrap: "anywhere" }}><strong dir="auto">{String(d.filename)}</strong> — <Badge>{DOC_STATUS_KEYS[String(d.status)] ? t(DOC_STATUS_KEYS[String(d.status)]) : statusLabel(t, d.status)} (<bdi dir="ltr">{String(d.progress_pct ?? 0)}%</bdi>)</Badge></span>
            <Button variant="danger" aria-label={`${t("delete")}: ${String(d.filename)}`} onClick={() => setDeleteDocId(String(d.id))}>{t("delete")}</Button>
          </div>
        ))}
      </Card>
      <ConfirmDialog
        open={deleteDocId !== null}
        title={t("confirmSensitiveTitle")}
        message={t("confirmDeleteMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setDeleteDocId(null)}
        onConfirm={async () => {
          if (deleteDocId) {
            setError(null);
            try {
              await apiFetch(`/documents/${deleteDocId}`, { method: "DELETE" });
              await onReload();
            } catch (err) {
              setError(friendlyError(err));
            } finally {
              setDeleteDocId(null);
            }
          }
        }}
      />
    </div>
  );
}

