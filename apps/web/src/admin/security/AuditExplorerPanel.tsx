import React, { useCallback, useEffect, useState } from "react";
import { auditActionLabel, auditOutcomeLabel, auditResourceLabel, shortId } from "../../i18n/auditLabels";
import { apiFetch, friendlyError } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import { formatDateTime } from "../../i18n/formatTime";
import { useI18n } from "../../i18n/I18nContext";

interface AuditEvent {
  id: string;
  action: string;
  resource_type: string;
  resource_id: string;
  actor_type: string;
  actor_id: string;
  outcome: string;
  occurred_at: string;
}

/** B02: audit-event explorer with action/resource filters + cursor paging. */
export function AuditExplorerPanel() {
  const { t, lang } = useI18n();
  const [items, setItems] = useState<AuditEvent[]>([]);
  const [action, setAction] = useState("");
  const [resourceType, setResourceType] = useState("");
  const [sortOrder, setSortOrder] = useState<"desc" | "asc">("desc");
  const [nextCursor, setNextCursor] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(
    async (cursor: string | null) => {
      setLoading(true);
      setError(null);
      try {
        const params = new URLSearchParams({ limit: "25", sort_order: sortOrder });
        if (action.trim()) params.set("action", action.trim());
        if (resourceType.trim()) params.set("resource_type", resourceType.trim());
        if (cursor) params.set("cursor", cursor);
        const res = await apiFetch<{ items: AuditEvent[]; next_cursor: string | null }>(`/audit/events?${params.toString()}`);
        setItems((prev) => (cursor ? [...prev, ...(res.items || [])] : res.items || []));
        setNextCursor(res.next_cursor || null);
      } catch (err) {
        setError(friendlyError(err));
      } finally {
        setLoading(false);
      }
    },
    [action, resourceType, sortOrder, t]
  );

  useEffect(() => {
    void load(null);
    // initial load only; filter changes apply on "Apply"
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  return (
    <section aria-label={t("auditExplorer")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>{t("auditExplorer")}</h3>
      </header>
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
        <input
          aria-label={t("auditFilterAction")}
          placeholder={t("auditFilterAction")}
          value={action}
          onChange={(e) => setAction(e.target.value)}
        />
        <input
          aria-label={t("auditFilterResource")}
          placeholder={t("auditFilterResource")}
          value={resourceType}
          onChange={(e) => setResourceType(e.target.value)}
        />
        <select aria-label={t("auditSort")} value={sortOrder} onChange={(e) => setSortOrder(e.target.value as "desc" | "asc")}>
          <option value="desc">{t("auditNewest")}</option>
          <option value="asc">{t("auditOldest")}</option>
        </select>
        <Button variant="secondary" disabled={loading} onClick={() => void load(null)}>
          {t("auditApply")}
        </Button>
      </div>
      {error ? <p role="alert">{error}</p> : null}
      {!error && !loading && items.length === 0 ? <p>{t("auditLogEmpty")}</p> : null}
      <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t("auditWhen")}</th>
            <th scope="col">{t("auditAction")}</th>
            <th scope="col">{t("auditResource")}</th>
            <th scope="col">{t("auditActor")}</th>
            <th scope="col">{t("auditOutcome")}</th>
          </tr>
        </thead>
        <tbody>
          {items.map((e) => (
            <tr key={e.id}>
              <td data-label={t("auditWhen")} dir={lang === "ar" ? "rtl" : "ltr"}>{formatDateTime(e.occurred_at, lang)}</td>
              <td data-label={t("auditAction")}>
                <Badge>{auditActionLabel(lang, e.action)}</Badge>
              </td>
              <td data-label={t("auditResource")}>
                <span title={String(e.resource_id)} dir="auto">{auditResourceLabel(lang, e.resource_type)} <bdi dir="ltr">{shortId(e.resource_id)}</bdi></span>
              </td>
              <td data-label={t("auditActor")}>
                <span title={String(e.actor_id)} dir="auto">{auditResourceLabel(lang, e.actor_type)} <bdi dir="ltr">{shortId(e.actor_id)}</bdi></span>
              </td>
              <td data-label={t("auditOutcome")}>
                <Badge>{auditOutcomeLabel(lang, e.outcome)}</Badge>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      {nextCursor ? (
        <Button variant="secondary" disabled={loading} onClick={() => void load(nextCursor)}>
          {t("auditLoadMore")}
        </Button>
      ) : null}
    </section>
  );
}
