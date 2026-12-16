import React, { useEffect, useMemo, useRef, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Button } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

type Candidate = Record<string, unknown>;

/**
 * W27: bulk approve/reject for pending memory items. One server call applies
 * the decision to every selected id (POST /memory/items/bulk-decide); per-item
 * outcomes come back as decided/skipped so a retry after a partial failure is
 * safe. Reuses the approvals screen's bulk-select copy keys.
 */
export function MemoryBulkDecideBar({ candidates, onDone, onError }: { candidates: Candidate[]; onDone: () => Promise<void> | void; onError: (msg: string) => void }) {
  const { t } = useI18n();
  const [selected, setSelected] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const ids = useMemo(() => candidates.map((c) => String(c.id)), [candidates]);
  const [results, setResults] = useState<{ id: string; label: string; ok: boolean }[]>([]);
  const selectAllRef = useRef<HTMLInputElement>(null);

  // Selection must not outlive the rows it names: after a reload or filter
  // change, drop ids that are no longer candidates so the count and the
  // select-all checkbox describe what is actually on screen.
  useEffect(() => {
    setSelected((cur) => cur.filter((id) => ids.includes(id)));
  }, [ids]);

  const validCount = selected.filter((id) => ids.includes(id)).length;
  const allSelected = ids.length > 0 && validCount === ids.length;

  // Tri-state: a partial selection shows the standard indeterminate mark.
  useEffect(() => {
    if (selectAllRef.current) selectAllRef.current.indeterminate = validCount > 0 && !allSelected;
  }, [validCount, allSelected]);

  if (ids.length === 0) return null;

  async function decide(decision: "active" | "rejected") {
    setBusy(true);
    try {
      const chosen = ids.filter((id) => selected.includes(id));
      const res = await apiFetch<{ decided: string[]; skipped: { id: string; reason: string }[] }>("/memory/items/bulk-decide", { method: "POST", body: JSON.stringify({ ids: chosen, decision }) });
      const skippedIds = new Set(res.skipped.map((s) => s.id));
      setResults(chosen.map((id) => ({ id, label: candidates.find((c) => String(c.id) === id)?.subject as string || id, ok: !skippedIds.has(id) })));
      setSelected([]);
      await onDone();
    } catch (err) {
      onError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  }

  return (
    <div style={{ marginBottom: 10 }}>
      <div style={{ display: "flex", flexWrap: "wrap", alignItems: "center", gap: 8, marginBottom: 8 }}>
        <label style={{ display: "flex", alignItems: "center", gap: 6 }}>
          <input ref={selectAllRef} type="checkbox" aria-label={t("approvalSelectAll")} checked={allSelected} disabled={busy} onChange={(e) => setSelected(e.target.checked ? ids : [])} />
          {t("approvalSelectAll")}
        </label>
        <span className="muted-text" aria-live="polite">{t("approvalSelectedCount")} {validCount}</span>
        <Button className="btn btn-primary btn-mini" disabled={busy || selected.length === 0} onClick={() => void decide("active")}>{t("approvalBulkApprove")}</Button>
        <Button variant="danger" className="btn btn-mini" disabled={busy || selected.length === 0} onClick={() => void decide("rejected")}>{t("approvalBulkReject")}</Button>
      </div>
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
        {candidates.map((c) => {
          const id = String(c.id);
          return (
            <label key={id} style={{ display: "flex", alignItems: "center", gap: 6 }}>
              <input
                type="checkbox"
                aria-label={`${t("approvalSelectRow")}: ${String(c.subject)}`}
                checked={selected.includes(id)}
                disabled={busy}
                onChange={(e) => setSelected((cur) => (e.target.checked ? [...cur, id] : cur.filter((x) => x !== id)))}
              />
              <span dir="auto">{String(c.subject)}</span>
            </label>
          );
        })}
      </div>
      {results.length > 0 && (
        <ul aria-live="polite" style={{ margin: "8px 0 0", paddingInlineStart: 18 }}>
          {results.map((r) => (
            <li key={r.id} style={{ color: r.ok ? "var(--success)" : "var(--danger)" }} dir="auto">
              {r.label}: {r.ok ? t("approvalBulkResultOk") : t("approvalBulkResultFail")}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
