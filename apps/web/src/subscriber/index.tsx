import { formatUsd } from "../formatUsd";
import React from "react";
import { apiFetch, apiFetchMe, ApiList } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { CollapsibleSection } from "./CollapsibleSection";
import { SubscriberAgentsList } from "./SubscriberAgentsList";
import { AgentOversightPanel } from "./AgentOversightPanel";
import { SubscriberChangelog, changelogTitle } from "./SubscriberChangelog";
import { latestChangelogSummary } from "./changelog";
import { SubscriberBudgetCard } from "./SubscriberBudgetCard";
import { SubscriberContactsPanel } from "./SubscriberContactsPanel";
import { SubscriberDataExport } from "./SubscriberDataExport";
import { SubscriberDocumentsList } from "./SubscriberDocumentsList";
import { SubscriberIntegrationsPage } from "./SubscriberIntegrationsPage";
import { SubscriberMemoryBrowser } from "./SubscriberMemoryBrowser";
import { SubscriberNotificationsCenter } from "./SubscriberNotificationsCenter";
import { SubscriberProfileSettings } from "./SubscriberProfileSettings";
import { SubscriberTasksPanel } from "./SubscriberTasksPanel";
import { SubscriberUsageChart } from "./SubscriberUsageChart";

/**
 * Lane C registry: subscriber-facing self-service panels mounted under the
 * "My Space" screen. Each panel sits in a CollapsibleSection so the page is
 * a compact list of headers; tapping one expands it inline. Header summaries
 * are cheap one-line status fetches (count, spend %, email).
 */

async function countItems(path: string): Promise<string> {
  const res = await apiFetch<ApiList>(path);
  return String((res.items || []).length);
}

async function unreadCount(): Promise<string> {
  const res = await apiFetch<ApiList>("/notifications");
  return String((res.items || []).filter((n) => !n.read_at).length);
}

async function budgetSummary(): Promise<string> {
  const res = await apiFetch<{ monthly_spend_usd?: number; monthly_limit_usd?: number }>("/budgets");
  const limit = Number(res.monthly_limit_usd) || 0;
  const spend = Number(res.monthly_spend_usd) || 0;
  if (limit <= 0) return formatUsd(spend);
  return `${Math.round((spend / limit) * 100)}%`;
}

async function usageSummary(): Promise<string> {
  const res = await apiFetch<ApiList>("/usage?limit=100");
  const total = (res.items || []).reduce((sum, r) => sum + (Number(r.cost_usd) || 0), 0);
  return formatUsd(total, 4);
}

async function profileSummary(): Promise<string> {
  const res = await apiFetchMe<{ user?: { email?: string } | null }>();
  return res.user?.email || "";
}

export function SubscriberPanels() {
  const { t, lang } = useI18n();
  return (
    <div className="subscriber-panels">
      <CollapsibleSection title={t("subTasksTitle")} loadSummary={() => countItems("/tasks?limit=100")}>
        <SubscriberTasksPanel />
      </CollapsibleSection>
      <CollapsibleSection title={t("subBudgetTitle")} loadSummary={budgetSummary}>
        <SubscriberBudgetCard />
      </CollapsibleSection>
      <CollapsibleSection title={t("subMemoryTitle")} loadSummary={() => countItems("/memory/search?limit=50")}>
        <SubscriberMemoryBrowser />
      </CollapsibleSection>
      <CollapsibleSection title={t("subDocsTitle")} loadSummary={() => countItems("/documents?limit=100")}>
        <SubscriberDocumentsList />
      </CollapsibleSection>
      <CollapsibleSection title={t("subContactsTitle")} loadSummary={() => countItems("/contacts?limit=500")}>
        <SubscriberContactsPanel />
      </CollapsibleSection>
      <CollapsibleSection title={t("subIntegrationsTitle")} loadSummary={() => countItems("/integrations")}>
        <SubscriberIntegrationsPage />
      </CollapsibleSection>
      <CollapsibleSection title={t("subNotificationsTitle")} loadSummary={unreadCount}>
        <SubscriberNotificationsCenter />
      </CollapsibleSection>
      <CollapsibleSection title={t("subUsageTitle")} loadSummary={usageSummary}>
        <SubscriberUsageChart />
      </CollapsibleSection>
      <CollapsibleSection title={t("subAgentsTitle")} loadSummary={() => countItems("/agents/instances?limit=100")}>
        <SubscriberAgentsList />
        <AgentOversightPanel />
      </CollapsibleSection>
      <CollapsibleSection title={t("subProfileTitle")} loadSummary={profileSummary}>
        <SubscriberProfileSettings />
      </CollapsibleSection>
      <CollapsibleSection title={changelogTitle(lang)} loadSummary={() => Promise.resolve(latestChangelogSummary(lang))}>
        <SubscriberChangelog />
      </CollapsibleSection>
      <CollapsibleSection title={t("subExportTitle")}>
        <SubscriberDataExport />
      </CollapsibleSection>
    </div>
  );
}
