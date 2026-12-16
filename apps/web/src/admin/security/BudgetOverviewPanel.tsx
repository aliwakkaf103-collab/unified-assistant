import React, { useCallback, useEffect, useMemo, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Button } from "../../components/ui";
import { useI18n } from "../../i18n/I18nContext";

interface Budget {
  daily_limit_usd?: number;
  monthly_limit_usd?: number;
  daily_spend_usd?: number;
  monthly_spend_usd?: number;
  [key: string]: unknown;
}

interface UsageRecord {
  id: string;
  agent_key: string;
  provider: string;
  model: string;
  tokens_in: number;
  tokens_out: number;
  cost_usd: number;
  created_at: string;
}

function pct(used: number, limit: number): number {
  if (!limit) return 0;
  return Math.min(100, Math.round((used / limit) * 100));
}

/** B07: budget/usage overview - limits vs actual spend and a per-agent
 * breakdown of recent usage records. */
export function BudgetOverviewPanel() {
  const { t } = useI18n();
  const [budget, setBudget] = useState<Budget | null>(null);
  const [usage, setUsage] = useState<UsageRecord[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [b, u] = await Promise.all([
        apiFetch<Budget>("/budgets"),
        apiFetch<{ items: UsageRecord[] }>("/usage?limit=100"),
      ]);
      setBudget(b);
      setUsage(u.items || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const byAgent = useMemo(() => {
    const acc: Record<string, { cost: number; tokens: number; runs: number }> = {};
    for (const r of usage) {
      const slot = (acc[r.agent_key] = acc[r.agent_key] || { cost: 0, tokens: 0, runs: 0 });
      slot.cost += Number(r.cost_usd) || 0;
      slot.tokens += (Number(r.tokens_in) || 0) + (Number(r.tokens_out) || 0);
      slot.runs += 1;
    }
    return Object.entries(acc).sort((a, b) => b[1].cost - a[1].cost);
  }, [usage]);

  const dailyUsed = Number(budget?.daily_spend_usd) || 0;
  const monthlyUsed = Number(budget?.monthly_spend_usd) || 0;
  const dailyLimit = Number(budget?.daily_limit_usd) || 0;
  const monthlyLimit = Number(budget?.monthly_limit_usd) || 0;

  return (
    <section aria-label={t("budgetOverview")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>{t("budgetOverview")}</h3>
        <Button variant="secondary" disabled={loading} onClick={() => void load()}>
          {t("refresh")}
        </Button>
      </header>
      {error ? <p role="alert">{error}</p> : null}
      {!error && !loading && byAgent.length === 0 ? <p>{t("budgetAgentsEmpty")}</p> : null}
      {budget ? (
        <div style={{ display: "flex", gap: 16, flexWrap: "wrap" }}>
          <div>
            <strong>{t("budgetDaily")}</strong>
            <div role="progressbar" aria-valuenow={pct(dailyUsed, dailyLimit)} aria-valuemin={0} aria-valuemax={100}>
              <bdi dir="ltr">{dailyUsed.toFixed(4)} / {dailyLimit ? dailyLimit.toFixed(2) : "-"}</bdi> {t("unitUsd")} ({pct(dailyUsed, dailyLimit)}%)
            </div>
          </div>
          <div>
            <strong>{t("budgetMonthly")}</strong>
            <div role="progressbar" aria-valuenow={pct(monthlyUsed, monthlyLimit)} aria-valuemin={0} aria-valuemax={100}>
              <bdi dir="ltr">{monthlyUsed.toFixed(4)} / {monthlyLimit ? monthlyLimit.toFixed(2) : "-"}</bdi> {t("unitUsd")} ({pct(monthlyUsed, monthlyLimit)}%)
            </div>
          </div>
        </div>
      ) : null}
      <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t("budgetAgent")}</th>
            <th scope="col">{t("budgetRuns")}</th>
            <th scope="col">{t("budgetTokens")}</th>
            <th scope="col">{t("budgetCost")}</th>
          </tr>
        </thead>
        <tbody>
          {byAgent.map(([agent, slot]) => (
            <tr key={agent}>
              <td data-label={t("budgetAgent")}>{agent}</td>
              <td data-label={t("budgetRuns")}>{slot.runs}</td>
              <td data-label={t("budgetTokens")}>{slot.tokens}</td>
              <td data-label={t("budgetCost")}>{slot.cost.toFixed(6)}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </section>
  );
}
