import { formatUsd } from "../formatUsd";
import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, ApiList, friendlyError } from "../api/client";
import { Button, Card } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { Pager, SortableTh, useTableControls } from "./tableControls";

const DAYS = 14;

/**
 * C07: subscriber's own usage chart. Aggregates /usage records (tenant-scoped
 * on the API) into daily cost buckets for the last 14 days and renders a
 * simple CSS bar chart plus a per-model cost breakdown.
 */
export function SubscriberUsageChart() {
  const { t } = useI18n();
  const [records, setRecords] = useState<Record<string, unknown>[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<ApiList>("/usage?limit=100");
      setRecords(res.items || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // Bucket by the viewer's local calendar day, not the UTC day: a cost made at
  // 1am local time belongs to the day the subscriber experienced, not yesterday.
  const daily = useMemo(() => {
    const dayKey = (d: Date) =>
      `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, "0")}-${String(d.getDate()).padStart(2, "0")}`;
    const buckets: { day: string; cost: number }[] = [];
    const index: Record<string, number> = {};
    const now = new Date();
    for (let i = DAYS - 1; i >= 0; i--) {
      // Local-date arithmetic (not now - i*24h) so DST transitions stay correct.
      const d = new Date(now.getFullYear(), now.getMonth(), now.getDate() - i);
      const k = dayKey(d);
      index[k] = buckets.length;
      buckets.push({ day: k, cost: 0 });
    }
    for (const r of records) {
      const ts = new Date(String(r.created_at || ""));
      if (Number.isNaN(ts.getTime())) continue;
      const i = index[dayKey(ts)];
      if (i !== undefined) buckets[i].cost += Number(r.cost_usd) || 0;
    }
    return buckets;
  }, [records]);

  const byModel = useMemo(() => {
    const totals: Record<string, number> = {};
    for (const r of records) {
      const model = String(r.model || "unknown");
      totals[model] = (totals[model] || 0) + (Number(r.cost_usd) || 0);
    }
    return Object.entries(totals);
  }, [records]);

  const tc = useTableControls<[string, number]>(
    byModel,
    {
      model: (r) => r[0],
      cost: (r) => r[1],
    },
    "cost",
    "desc",
  );

  const maxCost = Math.max(...daily.map((b) => b.cost), 0.000001);
  const total = daily.reduce((sum, b) => sum + b.cost, 0);

  return (
    <Card
      actions={
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {t("subRefresh")}
        </Button>
      }
    >
      {error && <p className="text-danger" role="alert">{error}</p>}
      <div style={{ marginBottom: 8 }}>
        {t("subUsageTotal")}: <bdi dir="ltr">{formatUsd(total, 4)}</bdi>
      </div>
      <div style={{ display: "flex", alignItems: "flex-end", gap: 4, height: 120, marginBottom: 16 }}>
        {daily.map((b) => (
          <div
            key={b.day}
            role="img"
            aria-label={`${b.day}: ${formatUsd(b.cost, 4)}`}
            title={`${b.day}: ${formatUsd(b.cost, 4)}`}
            style={{
              flex: 1,
              height: `${Math.max(2, (b.cost / maxCost) * 100)}%`,
              background: "var(--accent, #4f7cff)",
              borderRadius: 3,
              minHeight: 2,
            }}
          />
        ))}
      </div>
      {byModel.length > 0 && (
        <table className="data-table">
          <thead>
            <tr>
              <SortableTh label={t("subUsageColModel")} col="model" controls={tc} />
              <SortableTh label={t("subUsageColCost")} col="cost" controls={tc} />
            </tr>
          </thead>
          <tbody>
            {tc.pageItems.map(([model, cost]) => (
              <tr key={model}>
                <td data-label={t("subUsageColModel")}>{model}</td>
                <td data-label={t("subUsageColCost")}><bdi dir="ltr">{formatUsd(cost, 4)}</bdi></td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <Pager controls={tc} />
      {records.length === 0 && !loading && <span>{t("subUsageEmpty")}</span>}
    </Card>
  );
}
