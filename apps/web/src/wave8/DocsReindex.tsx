import React, { useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import type { TranslationKey } from "../i18n/translations";
import { Badge, Button, Card, EmptyState, StateBanner } from "../components/ui";

const STATUS_KEY: Record<string, TranslationKey> = { indexed: "docStatusIndexed", processing: "docStatusProcessing", failed: "docStatusFailed", queued: "docStatusQueued", pending: "docStatusQueued" };

type Reindexed = { id: string; status: string; progress_pct: number; chunks_count: number };

export function DocsReindex({ documents, onReload }: { documents: Record<string, unknown>[]; onReload: () => Promise<void> }) {
  const { t } = useI18n();
  const [running, setRunning] = useState<string | null>(null);
  const [done, setDone] = useState<Record<string, Reindexed>>({});
  const [error, setError] = useState<string | null>(null);

  async function reindex(id: string) {
    setError(null);
    setRunning(id);
    try {
      const r = await apiFetch<Reindexed>(`/documents/${id}/reindex`, { method: "POST" });
      setDone((d) => ({ ...d, [id]: r }));
      await onReload();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setRunning(null);
    }
  }

  return (
    <Card title={t("w8RiTitle")}>
      <p className="muted-text small" dir="auto">{t("w8RiHelp")}</p>
      {error && <StateBanner tone="error" message={error} />}
      {documents.length === 0 && <EmptyState message={t("w8RiEmpty")} />}
      {documents.map((d) => {
        const id = String(d.id);
        const status = running === id ? "processing" : String(d.status);
        const finished = done[id];
        return (
          <div key={id} className="w8-row">
            <span style={{ minWidth: 0, overflowWrap: "anywhere" }}>
              <strong dir="auto">{String(d.filename)}</strong> <Badge>{STATUS_KEY[status] ? t(STATUS_KEY[status]) : status}</Badge>
              {finished && <span className="muted-text small" role="status"> {t("w8RiDone").replace("{n}", String(finished.chunks_count))}</span>}
            </span>
            <Button variant="secondary" disabled={running !== null} aria-label={`${t("w8RiButton")}: ${String(d.filename)}`} onClick={() => reindex(id)}>
              {running === id ? t("w8RiRunning") : t("w8RiButton")}
            </Button>
          </div>
        );
      })}
    </Card>
  );
}
