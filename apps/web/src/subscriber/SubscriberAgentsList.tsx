import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Badge, Button, Card } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { Pager, SortableTh, useTableControls } from "./tableControls";
import type { TranslationKey } from "../i18n/translations";

/**
 * C08: subscriber's own agents list. Shows tenant-scoped agent instances
 * with state, autonomy level and last heartbeat, plus a state tally.
 */
const SUB_AGENT_STATE_KEYS: Record<string, TranslationKey> = {
  running: "subAgentStateRunning", active: "subAgentStateActive",
  failed: "subAgentStateFailed", error: "subAgentStateError",
  stopped: "subAgentStateStopped", paused: "subAgentStatePaused",
  created: "subAgentStateCreated", starting: "subAgentStateStarting",
};
const SUB_AUTONOMY_KEYS: Record<string, TranslationKey> = {
  "1": "subAutonomyL1", "2": "subAutonomyL2", "3": "subAutonomyL3", "4": "subAutonomyL4", "5": "subAutonomyL5",
};

export function SubscriberAgentsList() {
  const { t, lang } = useI18n();
  const [items, setItems] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ApiList>("/agents/instances?limit=100");
      setItems(res.items || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const counts = useMemo(() => {
    const tally: Record<string, number> = {};
    for (const item of items) {
      const state = String(item.state || "unknown");
      tally[state] = (tally[state] || 0) + 1;
    }
    return tally;
  }, [items]);

  const stateTone = (state: string): "neutral" | "success" | "warning" | "danger" => {
    if (["running", "active"].includes(state)) return "success";
    if (["failed", "error", "stopped"].includes(state)) return "danger";
    if (["paused", "created", "starting"].includes(state)) return "warning";
    return "neutral";
  };

  const tc = useTableControls<Record<string, unknown>>(items, {
    id: (x) => String(x.id || ""),
    state: (x) => String(x.state || ""),
    autonomy: (x) => Number(x.autonomy_level ?? 0),
    heartbeat: (x) => String(x.last_heartbeat_at || ""),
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
      <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 12 }}>
        {Object.entries(counts).map(([state, count]) => (
          <Badge key={state} tone={stateTone(state)}>
{SUB_AGENT_STATE_KEYS[state] ? t(SUB_AGENT_STATE_KEYS[state]) : state}: {count}
          </Badge>
        ))}
      </div>
      {items.length === 0 && !loading && <span>{t("subAgentsEmpty")}</span>}
      {items.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <SortableTh label={t("subAgentsColId")} col="id" controls={tc} />
              <SortableTh label={t("subAgentsColState")} col="state" controls={tc} />
              <SortableTh label={t("subAgentsColAutonomy")} col="autonomy" controls={tc} />
              <SortableTh label={t("subAgentsColHeartbeat")} col="heartbeat" controls={tc} />
            </tr>
          </thead>
          <tbody>
            {tc.pageItems.map((item) => (
              <tr key={String(item.id)}>
                <td data-label={t("subAgentsColId")} dir="ltr" style={{ fontFamily: "monospace", fontSize: 12 }}>{String(item.id || "").slice(0, 8)}</td>
                <td data-label={t("subAgentsColState")}>
                  <Badge tone={stateTone(String(item.state || ""))}>{SUB_AGENT_STATE_KEYS[String(item.state || "")] ? t(SUB_AGENT_STATE_KEYS[String(item.state || "")]) : String(item.state || "")}</Badge>
                </td>
                <td data-label={t("subAgentsColAutonomy")}>{SUB_AUTONOMY_KEYS[String(item.autonomy_level ?? "")] ? t(SUB_AUTONOMY_KEYS[String(item.autonomy_level ?? "")]) : String(item.autonomy_level ?? "")}</td>
<td data-label={t("subAgentsColHeartbeat")} dir="ltr">{item.last_heartbeat_at ? formatDateTime(item.last_heartbeat_at, lang) : t("subAgentsNoHeartbeat")}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager controls={tc} />
    </Card>
  );
}
