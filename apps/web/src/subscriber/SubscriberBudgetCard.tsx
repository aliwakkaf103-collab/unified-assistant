import { formatUsd } from "../formatUsd";
import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Badge, Button, Card } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

interface BudgetShape {
  daily_limit_usd?: number;
  monthly_limit_usd?: number;
  warn_threshold_pct?: number;
  critical_threshold_pct?: number;
  daily_spend_usd?: number;
  monthly_spend_usd?: number;
}

/**
 * C02: subscriber's own budget card. Self-fetches /budgets (tenant-scoped on
 * the API) and shows daily/monthly spend against limits with a status badge
 * driven by the tenant's warn/critical thresholds.
 */
export function SubscriberBudgetCard() {
  const { t } = useI18n();
  const [budget, setBudget] = useState<BudgetShape | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<BudgetShape>("/budgets");
      setBudget(res);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const pct = (spend: number, limit: number) => (limit > 0 ? Math.min(100, (spend / limit) * 100) : 0);

  const tone = (usedPct: number): "neutral" | "success" | "warning" | "danger" => {
    const warn = budget?.warn_threshold_pct ?? 70;
    const critical = budget?.critical_threshold_pct ?? 90;
    if (usedPct >= critical) return "danger";
    if (usedPct >= warn) return "warning";
    return "success";
  };

  const fmt = (n: number | undefined) => formatUsd(n);

  const daily = budget?.daily_spend_usd ?? 0;
  const monthly = budget?.monthly_spend_usd ?? 0;
  const dailyLimit = budget?.daily_limit_usd ?? 0;
  const monthlyLimit = budget?.monthly_limit_usd ?? 0;

  return (
    <Card
      actions={
        <Button variant="secondary" onClick={() => void load()} disabled={loading}>
          {t("subRefresh")}
        </Button>
      }
    >
      {error && <p className="text-danger" role="alert">{error}</p>}
      {!budget && !loading && !error && <span>{t("subBudgetEmpty")}</span>}
      {budget && (
        <div style={{ display: "flex", gap: 24, flexWrap: "wrap" }}>
          <div>
            <div style={{ marginBottom: 4 }}>
              <Badge tone={tone(pct(daily, dailyLimit))}>{t("subBudgetDaily")}</Badge>
            </div>
            <div>
              <bdi dir="ltr">{fmt(daily)} / {fmt(dailyLimit)} ({pct(daily, dailyLimit).toFixed(0)}%)</bdi>
            </div>
            <progress value={pct(daily, dailyLimit)} max={100} style={{ width: 200 }} />
          </div>
          <div>
            <div style={{ marginBottom: 4 }}>
              <Badge tone={tone(pct(monthly, monthlyLimit))}>{t("subBudgetMonthly")}</Badge>
            </div>
            <div>
              <bdi dir="ltr">{fmt(monthly)} / {fmt(monthlyLimit)} ({pct(monthly, monthlyLimit).toFixed(0)}%)</bdi>
            </div>
            <progress value={pct(monthly, monthlyLimit)} max={100} style={{ width: 200 }} />
          </div>
        </div>
      )}
    </Card>
  );
}
