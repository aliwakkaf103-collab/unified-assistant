import React, { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Badge, Button, Card, EmptyState, SkeletonList } from "../components/ui";
import { statusLabel } from "../i18n/statusLabel";
import { useI18n } from "../i18n/I18nContext";
import { Pager, SortableTh, useTableControls } from "./tableControls";

/**
 * C03: subscriber's own memory browser. Self-fetches /memory/search with an
 * optional text query and shows subject, type, status and confidence per
 * item. Tenant-scoped on the API.
 */
export function SubscriberMemoryBrowser() {
  const { t } = useI18n();
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Two quick searches can resolve out of order; only the latest load may apply.
  const loadSeqRef = useRef(0);

  const load = useCallback(async (q: string) => {
    const seq = ++loadSeqRef.current;
    setLoading(true);
    setError(null);
    try {
      const path = q.trim() ? `/memory/search?query=${encodeURIComponent(q.trim())}&limit=50` : "/memory/search?limit=50";
      const res = await apiFetch<ApiList>(path);
      if (seq !== loadSeqRef.current) return;
      setItems(res.items || []);
    } catch (err) {
      if (seq !== loadSeqRef.current) return;
      setError(friendlyError(err));
    } finally {
      if (seq === loadSeqRef.current) setLoading(false);
    }
  }, []);

  const exportMemory = useCallback(async () => {
    setExporting(true);
    setError(null);
    try {
      const data = await apiFetch<unknown>("/memory/export");
      const url = URL.createObjectURL(new Blob([JSON.stringify(data, null, 2)], { type: "application/json" }));
      const a = document.createElement("a");
      a.href = url;
      a.download = `a30-memory-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setExporting(false);
    }
  }, []);

  useEffect(() => {
    void load("");
  }, [load]);

  const tc = useTableControls<Record<string, unknown>>(items, {
    subject: (x) => String(x.subject || ""),
    memory_type: (x) => String(x.memory_type || ""),
    content: (x) => String(x.content || ""),
    status: (x) => String(x.status || ""),
    confidence: (x) => Number(x.confidence ?? 0),
  });

  return (
    <Card>
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void load(query);
        }}
        style={{ display: "flex", gap: 8, marginBottom: 12 }}
      >
        <input
          type="search"
          aria-label={t("subMemorySearchPlaceholder")}
          value={query}
          onChange={(e) => setQuery(e.target.value)}
          placeholder={t("subMemorySearchPlaceholder")}
          style={{ flex: 1 }}
        />
        <Button type="submit" variant="secondary" disabled={loading}>
          {t("subMemorySearch")}
        </Button>
        <Button type="button" variant="secondary" onClick={() => void exportMemory()} disabled={exporting}>
          {t("subMemoryExport")}
        </Button>
      </form>
      {error && <p className="text-danger" role="alert">{error}</p>}
      {items.length === 0 && loading && <SkeletonList />}
      {items.length === 0 && !loading && <EmptyState message={t("subMemoryEmpty")} />}
      {items.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <SortableTh label={t("subMemoryColSubject")} col="subject" controls={tc} />
              <SortableTh label={t("subMemoryColType")} col="memory_type" controls={tc} />
              <SortableTh label={t("subMemoryColContent")} col="content" controls={tc} />
              <SortableTh label={t("subMemoryColStatus")} col="status" controls={tc} />
              <SortableTh label={t("subMemoryColConfidence")} col="confidence" controls={tc} />
            </tr>
          </thead>
          <tbody>
            {tc.pageItems.map((item) => (
              <tr key={String(item.id)}>
                <td data-label={t("subMemoryColSubject")} dir="auto">{String(item.subject || "")}</td>
                <td data-label={t("subMemoryColType")}>{String(item.memory_type || "")}</td>
                <td data-label={t("subMemoryColContent")} style={{ maxWidth: 360, overflow: "hidden", textOverflow: "ellipsis", whiteSpace: "nowrap" }}>
                  {String(item.content || "")}
                </td>
                <td data-label={t("subMemoryColStatus")}>
                  <Badge tone={String(item.status) === "active" ? "success" : "neutral"}>{statusLabel(t, item.status || "")}</Badge>
                </td>
                <td data-label={t("subMemoryColConfidence")}>{typeof item.confidence === "number" ? item.confidence.toFixed(2) : String(item.confidence ?? "")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager controls={tc} />
    </Card>
  );
}
