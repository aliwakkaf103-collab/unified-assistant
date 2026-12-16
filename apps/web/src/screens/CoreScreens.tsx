import React, { useEffect, useState } from "react";
import { actionTypeLabel } from "../i18n/actionTypeLabel";
import { TASK_FILTER_ALL, filterTasksByStatus, presentStatuses, readTaskStatusFilter, writeTaskStatusFilter } from "./taskFilter";
import { statusLabel } from "../i18n/statusLabel";
import { auditActionLabel } from "../i18n/auditLabels";
import { apiFetch, ApiList, friendlyError, newIdempotencyKey } from "../api/client";
import { isEscapeDismiss } from "../components/keys";
import { whenVisible } from "../components/polling";
import { guardedSubmit, parseBoundedAmount } from "../components/guard";
import { Badge, Button, Card, ConfirmDialog, EmptyState, MiniBarChart, SkeletonList, StateBanner } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";
import { TranslationKey } from "../i18n/translations";
import { projectFormError } from "./projectForm";
import { agentDisplayName, agentResponsibility, localizeNumberText } from "./agentLabels";
import { TaskTree } from "../components/TaskTree";
import { RISK_KEYS } from "./riskKeys";
import { localizeDigits, localizeDigitsText } from "./digits";
export { localizeDigits, localizeDigitsText };

export function ProjectsScreen({
  projects,
  activeProjectId,
  onSelectProject,
  onReload,
}: {
  projects: Record<string, unknown>[];
  activeProjectId: string;
  onSelectProject: (id: string) => void;
  onReload: () => Promise<void>;
}) {
  const { t, lang } = useI18n();
  const [name, setName] = useState("");
  const [key, setKey] = useState("");
  const [description, setDescription] = useState("");
  const [editingId, setEditingId] = useState("");
  const [editName, setEditName] = useState("");
  const [editDescription, setEditDescription] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);

  async function createProject(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSuccess(null);
    const normalizedKey = key.trim().toLowerCase();
    const formError = projectFormError(name, normalizedKey);
    if (formError) {
      setError(t(formError));
      return;
    }
    try {
      const created = await apiFetch<{ id: string }>("/projects", {
        method: "POST",
        headers: { "Idempotency-Key": newIdempotencyKey() },
        body: JSON.stringify({ key: normalizedKey, name: name.trim(), description: description.trim() }),
      });
      setName("");
      setKey("");
      setDescription("");
      await onReload();
      onSelectProject(created.id);
      setSuccess(t("projectCreated"));
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  function beginEdit(project: Record<string, unknown>) {
    setEditingId(String(project.id));
    setEditName(String(project.name || ""));
    setEditDescription(String(project.description || ""));
    setError(null);
    setSuccess(null);
  }

  async function saveProject(e: React.FormEvent) {
    e.preventDefault();
    if (!editingId) return;
    setError(null);
    setSuccess(null);
    const formError = projectFormError(editName);
    if (formError) {
      setError(t(formError));
      return;
    }
    try {
      await apiFetch(`/projects/${editingId}`, {
        method: "PATCH",
        body: JSON.stringify({ name: editName.trim(), description: editDescription.trim() }),
      });
      setEditingId("");
      await onReload();
      setSuccess(t("projectUpdated"));
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  const activeProjects = projects.filter((project) => String(project.status || "active") === "active");

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {error && <StateBanner tone="error" message={error} />}
      {success && <StateBanner tone="success" message={success} />}
      <Card title={t("createProject")}>
        <form onSubmit={guardedSubmit("core:createProject:1", createProject)} style={{ display: "grid", gap: 10 }}>
          <label>
            <span>{t("projectName")}</span>
            <input className="input" required maxLength={200} value={name} onChange={(e) => setName(e.target.value)} />
          </label>
          <label>
            <span>{t("projectKey")}</span>
            <input className="input" dir="ltr" autoCapitalize="none" autoCorrect="off" autoComplete="off" spellCheck={false} required minLength={2} maxLength={64} pattern="[a-zA-Z0-9_-]+" value={key} onChange={(e) => setKey(e.target.value)} />
          </label>
          <label>
            <span>{t("projectDescription")}</span>
            <textarea className="input" rows={3} maxLength={2000} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <div><Button type="submit">{t("createProject")}</Button></div>
        </form>
      </Card>

      <Card title={t("projectManagement")}>
        {projects.length === 0 ? (
          <p style={{ color: "var(--text-secondary)" }}>{t("noProjects")}</p>
        ) : (
          <div style={{ display: "grid", gap: 12 }}>
            {projects.map((project) => {
              const id = String(project.id);
              const isActive = String(project.status || "active") === "active";
              const selected = id === activeProjectId;
              return (
                <div key={id} style={{ border: "1px solid var(--border-subtle)", borderRadius: 10, padding: 12, display: "grid", gap: 10 }}>
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: 10, flexWrap: "wrap" }}>
                    <div style={{ display: "grid", gap: 5 }}>
                      <strong dir="auto">{String(project.name || "")}</strong>
                      <div style={{ display: "flex", gap: 6, alignItems: "center", flexWrap: "wrap" }}>
                        <Badge>{String(project.key || "")}</Badge>
                        {selected && <Badge tone="success">{t("activeProject")}</Badge>}
                        {!isActive && <Badge tone="warning">{t("archivedProject")}</Badge>}
                      </div>
                      {project.description ? <span style={{ color: "var(--text-secondary)", fontSize: 13 }} dir="auto">{String(project.description)}</span> : null}
                    </div>
                    <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
                      <Button variant="secondary" disabled={!isActive || selected} onClick={() => onSelectProject(id)}>{t("setActiveProject")}</Button>
                      <Button variant="secondary" onClick={() => beginEdit(project)}>{t("editProject")}</Button>
                    </div>
                  </div>
                  {editingId === id && (
                    <form
                      onSubmit={guardedSubmit("core:saveProject:2", saveProject)}
                      onKeyDown={(e) => {
                        // Escape backs out of editing without saving, matching the
                        // chat surface's dismiss conventions.
                        if (isEscapeDismiss(e)) {
                          e.preventDefault();
                          setEditingId("");
                        }
                      }}
                      style={{ display: "grid", gap: 8, borderTop: "1px solid var(--border-subtle)", paddingTop: 10 }}
                    >
                      <label>
                        <span>{t("projectName")}</span>
                        <input className="input" required maxLength={200} value={editName} onChange={(e) => setEditName(e.target.value)} />
                      </label>
                      <label>
                        <span>{t("projectDescription")}</span>
                        <textarea className="input" rows={3} maxLength={2000} value={editDescription} onChange={(e) => setEditDescription(e.target.value)} />
                      </label>
                      <div style={{ display: "flex", gap: 8 }}>
                        <Button type="submit">{t("saveProject")}</Button>
                        <Button variant="secondary" type="button" onClick={() => setEditingId("")}>{t("cancel")}</Button>
                      </div>
                    </form>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </Card>
      <p style={{ color: "var(--text-secondary)", fontSize: 12 }}>{localizeDigits(activeProjects.length, lang)} / {localizeDigits(projects.length, lang)} {t("activeProject")}</p>
    </div>
  );
}

function PlatformHealthCard() {
  const { t } = useI18n();
  const [health, setHealth] = useState<Record<string, unknown> | null>(null);
  useEffect(() => {
    apiFetch<Record<string, unknown>>("/admin/health").then(setHealth).catch(() => setHealth(null));
  }, []);
  if (!health) return null;
  const tasks = (health.tasks as Record<string, unknown>) || {};
  return (
    <Card title={t("healthTitle")}>
      <p>{t("healthCommit")}: <strong dir="auto">{String(health.git_commit || "-")}</strong></p>
      <p>{t("healthCompleted24")}: <strong dir="auto">{String(tasks.completed_24h ?? 0)}</strong> · {t("healthFailed24")}: <strong dir="auto">{String(tasks.failed_24h ?? 0)}</strong></p>
      <p>{t("healthMessages24")}: <strong dir="auto">{String(health.messages_24h ?? 0)}</strong> · {t("healthOutbox")}: <strong dir="auto">{String(health.outbox_pending ?? 0)}</strong></p>
      <p>{t("healthAccounts")}: <strong dir="auto">{String(health.accounts ?? 0)}</strong></p>
    </Card>
  );
}

function BudgetBar({ label, spend, limit, warn, critical }: { label: string; spend: number; limit: number; warn: number; critical: number }) {
  const pct = limit > 0 ? Math.min(100, (spend / limit) * 100) : 0;
  const color = pct >= critical ? "var(--danger)" : pct >= warn ? "var(--warning)" : "var(--success)";
  return (
    <div style={{ marginBottom: 8 }}>
      <p style={{ margin: "0 0 4px" }}>{label}: <strong dir="ltr">${spend.toFixed(4)}</strong> / <bdi dir="ltr">${limit}</bdi></p>
      <div role="progressbar" aria-label={label} aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)} style={{ height: 6, borderRadius: 3, background: "var(--border)" }}>
        <div style={{ height: 6, borderRadius: 3, width: pct + "%", background: color, transition: "width .4s" }} />
      </div>
    </div>
  );
}

function LiveBudgetCard({ initial }: { initial: Record<string, unknown> | null }) {
  const { t } = useI18n();
  const [budget, setBudget] = useState<Record<string, unknown> | null>(initial);
  useEffect(() => {
    let alive = true;
    const tick = () => {
      apiFetch<Record<string, unknown>>("/budgets").then((b) => { if (alive) setBudget(b); }).catch(() => {});
    };
    tick();
    const id = setInterval(whenVisible(tick), 30000);
    return () => { alive = false; clearInterval(id); };
  }, []);
  const warn = Number(budget?.warn_threshold_pct ?? 70);
  const critical = Number(budget?.critical_threshold_pct ?? 90);
  return (
    <Card title={t("chartUsageTitle")}>
      <BudgetBar label={t("dailySpend")} spend={Number(budget?.daily_spend_usd ?? 0)} limit={Number(budget?.daily_limit_usd ?? 10)} warn={warn} critical={critical} />
      <BudgetBar label={t("monthlySpend")} spend={Number(budget?.monthly_spend_usd ?? 0)} limit={Number(budget?.monthly_limit_usd ?? 200)} warn={warn} critical={critical} />
      <p style={{ color: "var(--success)", fontSize: 11, margin: 0 }}>● {t("liveNow")}</p>
    </Card>
  );
}

// Arabic plural + digit handling for relative timestamps: Syrian forms
// (دقيقة/دقيقتين/دقايق, ساعة/ساعتين/ساعات) with Eastern Arabic digits.
export function relativeTime(iso: unknown, t: (key: TranslationKey) => string, lang: string): string {
  const ms = Date.now() - new Date(String(iso || "")).getTime();
  if (!Number.isFinite(ms)) return "";
  const minutes = Math.max(0, Math.floor(ms / 60000));
  if (minutes < 1) return t("agoNow");
  if (minutes < 60) {
    if (minutes === 1) return t("agoMinute1");
    if (minutes === 2) return t("agoMinutes2");
    const key = minutes <= 10 ? "agoMinutesFew" : "agoMinutesMany";
    return t(key).replace("{n}", localizeDigits(minutes, lang));
  }
  const hours = Math.floor(minutes / 60);
  if (hours < 24) {
    if (hours === 1) return t("agoHour1");
    if (hours === 2) return t("agoHours2");
    const key = hours <= 10 ? "agoHoursFew" : "agoHoursMany";
    return t(key).replace("{n}", localizeDigits(hours, lang));
  }
  return new Date(String(iso)).toLocaleDateString(lang === "ar" ? "ar-u-nu-latn" : "en", { month: "short", day: "numeric" });
}

export function PendingApprovalsCard({
  approvals,
  onReload,
  onGoToApprovals,
}: {
  approvals: Record<string, unknown>[];
  onReload: () => Promise<void>;
  onGoToApprovals: () => void;
}) {
  const { t, lang } = useI18n();
  const [pendingAction, setPendingAction] = useState<{ id: string; decision: "approved" | "rejected" } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const pending = approvals.filter((a) => a.status === "pending");
  return (
    <Card
      title={t("approvalsForYou")}
      actions={pending.length > 0 ? <button type="button" className="link-btn" onClick={onGoToApprovals}>{t("viewAll")}</button> : undefined}
    >
      {error && <StateBanner tone="error" message={error} />}
      {pending.length === 0 ? (
        <EmptyState message={t("noPendingApprovals")} />
      ) : (
        pending.slice(0, 3).map((a) => (
          <div key={String(a.id)} className="approval-row">
            <div className="approval-info">
              <strong dir="auto">{actionTypeLabel(a.action_type, lang)}</strong>
              <Badge tone="warning">{RISK_KEYS[String(a.risk_level)] ? t(RISK_KEYS[String(a.risk_level)]) : String(a.risk_level || "")}</Badge>
              <span className="muted-text small">{relativeTime(a.created_at, t, lang)}</span>
            </div>
            <div className="approval-actions">
              <Button className="btn btn-primary btn-mini" aria-label={`${t("approve")}: ${actionTypeLabel(a.action_type, lang)}`} onClick={() => setPendingAction({ id: String(a.id), decision: "approved" })}>{t("approve")}</Button>
              <Button variant="secondary" className="btn btn-secondary btn-mini" aria-label={`${t("reject")}: ${actionTypeLabel(a.action_type, lang)}`} onClick={() => setPendingAction({ id: String(a.id), decision: "rejected" })}>{t("reject")}</Button>
            </div>
          </div>
        ))
      )}
      <ConfirmDialog
        open={pendingAction !== null}
        title={t("confirmSensitiveTitle")}
        message={t("confirmApprovalMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setPendingAction(null)}
        onConfirm={async () => {
          if (!pendingAction) return;
          const action = pendingAction;
          setPendingAction(null);
          setError(null);
          try {
            await apiFetch(`/approvals/${action.id}/decision`, {
              method: "POST",
              body: JSON.stringify({ decision: action.decision, reason: action.decision }),
            });
            await onReload();
          } catch (err) {
            setError(friendlyError(err));
          }
        }}
      />
    </Card>
  );
}

function RecentActivityCard({ audits }: { audits: Record<string, unknown>[] }) {
  const { t, lang } = useI18n();
  const rows = audits.slice(0, 4);
  return (
    <Card title={t("recentActivity")}>
      {rows.length === 0 ? (
        <p className="muted-text">{t("emptyActivity")}</p>
      ) : (
        rows.map((row) => {
          const outcome = String(row.outcome || "");
          const tone = outcome === "success" ? "var(--success)" : outcome === "failure" || outcome === "failed" || outcome === "denied" ? "var(--danger)" : "var(--warning)";
          return (
            <div key={String(row.id)} className="activity-row">
              <span className="activity-dot" style={{ background: tone }} aria-hidden="true" />
              <span className="activity-text" dir="auto">{auditActionLabel(lang, row.action)}</span>
              <span className="muted-text small">{relativeTime(row.occurred_at, t, lang)}</span>
            </div>
          );
        })
      )}
    </Card>
  );
}

export function DashboardScreen({
  projects,
  agents,
  tasks,
  approvals,
  budget,
  audits,
  onReload,
  onGoToApprovals,
  loading,
}: {
  projects: Record<string, unknown>[];
  agents: Record<string, unknown>[];
  tasks: Record<string, unknown>[];
  approvals: Record<string, unknown>[];
  budget: Record<string, unknown> | null;
  audits: Record<string, unknown>[];
  onReload: () => Promise<void>;
  onGoToApprovals: () => void;
  loading?: boolean;
}) {
  const { t, lang } = useI18n();
  const statusCounts = tasks.reduce<Record<string, number>>((acc, item) => {
    const st = String(item.status || "unknown");
    acc[st] = (acc[st] || 0) + 1;
    return acc;
  }, {});

  // Chart labels are backend task statuses; translate the known ones and keep
  // any new status readable instead of blank.
  const chartItems = Object.entries(statusCounts).map(([label, value]) => {
    const key = TASK_STATUS_KEYS[label];
    return { label: key ? t(key) : label, value };
  });
  const pendingCount = approvals.filter((a) => a.status === "pending").length;

  // B007: on cold start the KPIs would flash "0" while the first load is in
  // flight; show skeleton blocks in the same grid instead. Skeletons are
  // aria-hidden - the card titles already announce what is coming.
  if (loading) {
    return (
      <div className="dashboard" aria-busy="true">
        <div className="grid-cards kpi-grid">
          {[t("kpiProjects"), t("kpiAgents"), t("kpiTasks"), t("kpiApprovals")].map((title) => (
            <Card key={title} title={title}><span className="skeleton skeleton-kpi" aria-hidden="true" /></Card>
          ))}
        </div>
        <Card title={t("chartTasksTitle")}><span className="skeleton skeleton-block" aria-hidden="true" /></Card>
      </div>
    );
  }
  return (
    <div className="dashboard">
      <div className="grid-cards kpi-grid">
        <Card title={t("kpiProjects")}><strong className="kpi-value">{localizeDigits(projects.length, lang)}</strong></Card>
        <Card title={t("kpiAgents")}><strong className="kpi-value">{localizeDigits(agents.length, lang)}</strong></Card>
        <Card title={t("kpiTasks")}><strong className="kpi-value">{localizeDigits(tasks.length, lang)}</strong></Card>
        <Card title={t("kpiApprovals")}>
          <strong className="kpi-value" style={pendingCount > 0 ? { color: "var(--warning)" } : undefined}>{localizeDigits(pendingCount, lang)}</strong>
        </Card>
      </div>
      <PendingApprovalsCard approvals={approvals} onReload={onReload} onGoToApprovals={onGoToApprovals} />
      <div className="dashboard-grid">
        <Card title={t("chartTasksTitle")}>
          {chartItems.length === 0 ? <p className="muted-text">{t("emptyChart")}</p> : <MiniBarChart items={chartItems} formatValue={(n) => localizeDigits(n, lang)} />}
        </Card>
        <div className="dashboard-stack">
          <LiveBudgetCard initial={budget} />
          <PlatformHealthCard />
        </div>
      </div>
      <RecentActivityCard audits={audits} />
    </div>
  );
}

const TASK_STATUS_KEYS: Record<string, TranslationKey> = {
  queued: "statusQueued", pending: "statusPending", running: "statusRunning", completed: "statusCompleted",
  failed: "statusFailed", cancelled: "statusCancelled", expired: "statusExpired",
};
const TASK_TYPE_KEYS: Record<string, TranslationKey> = {
  research: "taskTypeResearch",
  conversation: "taskTypeConversation",
  conversation_search: "taskTypeConversationSearch",
  conversation_title: "taskTypeConversationTitle",
  memory_extraction: "taskTypeMemoryExtraction",
};

export function TasksScreen({
  projectId,
  tasks,
  onReload,
  loading = false,
}: {
  projectId: string;
  tasks: Record<string, unknown>[];
  onReload: () => Promise<void>;
  loading?: boolean;
}) {
  const { t } = useI18n();
  const [prompt, setPrompt] = useState("");
  const [manualTitle, setManualTitle] = useState("");
  const [manualType, setManualType] = useState("research");
  const [manualPriority, setManualPriority] = useState(2);
  const [manualInput, setManualInput] = useState<Record<string, unknown>>({});
  const [templates, setTemplates] = useState<Record<string, unknown>[]>([]);
  const [templateId, setTemplateId] = useState("");
  const [deleteTemplateOpen, setDeleteTemplateOpen] = useState(false);
  const [clarifications, setClarifications] = useState<string[]>([]);
  const [cancelTarget, setCancelTarget] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [expandedId, setExpandedId] = useState<string | null>(null);
  const [statusFilter, setStatusFilter] = useState<string>(() => readTaskStatusFilter(window.location.search));
  const visibleTasks = filterTasksByStatus(tasks, statusFilter);

  function pickStatusFilter(status: string) {
    setStatusFilter(status);
    writeTaskStatusFilter(status);
  }

  const TERMINAL = ["completed", "failed", "cancelled", "expired"];
  const hasActive = tasks.some((tk) => !TERMINAL.includes(String(tk.status)));

  useEffect(() => {
    if (!hasActive) return;
    const timer = setInterval(whenVisible(() => {
      void onReload();
    }), 3000);
    return () => clearInterval(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [hasActive]);

  function taskResultView(tk: Record<string, unknown>) {
    const res = (tk.result && typeof tk.result === "object" ? tk.result : null) as Record<string, unknown> | null;
    const err = (tk.error_detail && typeof tk.error_detail === "object" ? tk.error_detail : null) as Record<string, unknown> | null;
    if (!res && !err) return <span style={{ color: "var(--text-secondary)" }}>{t("taskNoResult")}</span>;
    const steps = res && Array.isArray(res.steps) ? (res.steps as Record<string, unknown>[]) : [];
    return (
      <div style={{ display: "flex", flexDirection: "column", gap: 8, padding: "10px 4px" }}>
        {res && Boolean(res.summary) && (
          <div style={{ background: "var(--bg-elevated)", padding: 10, borderRadius: 8, whiteSpace: "pre-wrap" }} dir="auto">{String(res.summary)}</div>
        )}
        {res && (
          <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
            {Boolean(res.model) && <Badge>{String(res.model)}</Badge>}
            {Boolean(res.agent_key) && <Badge>{String(res.agent_key)}</Badge>}
            {typeof res.tokens_used === "number" && <Badge>{String(res.tokens_used)} {t("taskTokens")}</Badge>}
          </div>
        )}
        {steps.length > 0 && (
          <div style={{ display: "flex", flexDirection: "column", gap: 4 }}>
            {steps.map((st) => (
              <div key={String(st.step_id)} style={{ fontSize: 12, color: "var(--text-secondary)" }}>
                {String(st.step_id)}: {String(st.tool)} - {st.ok ? t("taskStepOk") : t("taskStepFailed")}
              </div>
            ))}
          </div>
        )}
        {err && (
          <div role="alert" style={{ background: "var(--bg-elevated)", padding: 10, borderRadius: 8, color: "var(--danger)", whiteSpace: "pre-wrap" }}>
            {String(err.reason || err.error || t("taskErrorGeneric"))}
          </div>
        )}
      </div>
    );
  }

  async function handlePlan(e: React.FormEvent) {
    e.preventDefault();
    if (!prompt.trim() || !projectId) return;
    setError(null);
    setClarifications([]);
    try {
      const res = await apiFetch<{ plan: { is_ambiguous: boolean; clarification_questions: string[] } }>("/tasks/plan", {
        method: "POST",
        body: JSON.stringify({ project_id: projectId, prompt: prompt.trim(), auto_create_task: true }),
      });
      if (res.plan?.is_ambiguous) {
        setClarifications(res.plan.clarification_questions || []);
      } else {
        setPrompt("");
        await onReload();
      }
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  async function loadTemplates() {
    try {
      const r = await apiFetch<{ items: Record<string, unknown>[] }>("/task-templates");
      setTemplates(r.items);
    } catch {
      setTemplates([]);
    }
  }

  useEffect(() => {
    void loadTemplates();
  }, []);

  function applyTemplate(id: string) {
    setTemplateId(id);
    const tpl = templates.find((x) => String(x.id) === id);
    if (!tpl) return;
    setManualTitle(String(tpl.title));
    setManualType(String(tpl.task_type));
    setManualPriority(Number(tpl.priority) || 2);
    setManualInput((tpl.input && typeof tpl.input === "object" ? tpl.input : {}) as Record<string, unknown>);
  }

  async function saveTemplate() {
    if (!manualTitle.trim()) return;
    setError(null);
    try {
      const saved = await apiFetch<{ id: string }>("/task-templates", {
        method: "POST",
        body: JSON.stringify({ name: manualTitle.trim().slice(0, 100), title: manualTitle.trim(), task_type: manualType, priority: manualPriority, input: manualInput }),
      });
      await loadTemplates();
      setTemplateId(saved.id);
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  async function handleManualCreate(e: React.FormEvent) {
    e.preventDefault();
    if (!manualTitle.trim() || !projectId) return;
    setError(null);
    try {
      await apiFetch("/tasks", {
        method: "POST",
        headers: { "Idempotency-Key": newIdempotencyKey() },
        body: JSON.stringify({ project_id: projectId, title: manualTitle.trim(), task_type: manualType, priority: manualPriority, input: manualInput }),
      });
      setManualTitle("");
      setManualType("research");
      setManualPriority(2);
      setManualInput({});
      setTemplateId("");
      await onReload();
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      {error && <StateBanner tone="error" message={error} />}
      {clarifications.length > 0 && (
        <StateBanner tone="info" message={`${t("clarificationNeeded")} ${clarifications.join(" | ")}`} />
      )}
      {!projectId && <StateBanner tone="info" message={t("selectProjectFirst")} />}
      <Card title={t("navTasks")}>
        <form onSubmit={guardedSubmit("core:handlePlan:3", handlePlan)} className="task-form" style={{ display: "flex", gap: 8, marginBottom: 10 }}>
          <input className="input" aria-label={t("promptPlaceholder")} value={prompt} onChange={(e) => setPrompt(e.target.value)} placeholder={t("promptPlaceholder")} disabled={!projectId} />
          <Button type="submit" disabled={!projectId || !prompt.trim()}>{t("planAndRun")}</Button>
        </form>
        <form onSubmit={guardedSubmit("core:handleManualCreate:4", handleManualCreate)} className="task-form" style={{ display: "flex", gap: 8, marginBottom: 16 }}>
          <input className="input" aria-label={t("manualTaskPlaceholder")} value={manualTitle} onChange={(e) => setManualTitle(e.target.value)} placeholder={t("manualTaskPlaceholder")} disabled={!projectId} />
          <Button variant="secondary" type="submit" disabled={!projectId || !manualTitle.trim()}>{t("create")}</Button>
        </form>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap", marginBottom: 16 }}>
          <select className="select" aria-label={t("templateUse")} style={{ flex: "1 1 180px" }} value={templateId} onChange={(e) => applyTemplate(e.target.value)} disabled={!projectId}>
            <option value="">{t("templateNone")}</option>
            {templates.map((tp) => <option key={String(tp.id)} value={String(tp.id)}>{String(tp.name)}</option>)}
          </select>
          <Button variant="secondary" type="button" onClick={() => void saveTemplate()} disabled={!projectId || !manualTitle.trim()}>{t("templateSave")}</Button>
          {templateId && <Button variant="danger" type="button" onClick={() => setDeleteTemplateOpen(true)}>{t("templateDelete")}</Button>}
        </div>

        <div className="filter-row" role="group" aria-label={t("colStatus")} hidden={tasks.length === 0}>
          <button type="button" className={`filter-chip${statusFilter === TASK_FILTER_ALL ? " filter-chip-active" : ""}`} aria-pressed={statusFilter === TASK_FILTER_ALL} onClick={() => pickStatusFilter(TASK_FILTER_ALL)}>{t("filterAllStatuses")}</button>
          {presentStatuses(tasks).map((st) => (
            <button key={st} type="button" className={`filter-chip${statusFilter === st ? " filter-chip-active" : ""}`} aria-pressed={statusFilter === st} onClick={() => pickStatusFilter(st)}>{statusLabel(t, st)}</button>
          ))}
        </div>
        <div className="table-wrap" hidden={tasks.length === 0}>
          <table className="data-table">
            <thead>
              <tr>
                <th scope="col">{t("colTitle")}</th>
                <th scope="col">{t("colType")}</th>
                <th scope="col">{t("colStatus")}</th>
                <th scope="col">{t("colActions")}</th>
              </tr>
            </thead>
            <tbody>
              {visibleTasks.map((tk) => {
                const expanded = expandedId === String(tk.id);
                return (
                  <React.Fragment key={String(tk.id)}>
                    <tr onClick={() => setExpandedId(expanded ? null : String(tk.id))} style={{ cursor: "pointer" }}>
                      <td data-label={t("colTitle")} dir="auto">
                        <button
                          type="button"
                          className="task-expand-toggle"
                          aria-expanded={expanded}
                          aria-controls={`task-detail-${String(tk.id)}`}
                          aria-label={`${t("taskToggleDetails")}: ${String(tk.title)}`}
                          onClick={(e) => { e.stopPropagation(); setExpandedId(expanded ? null : String(tk.id)); }}
                          style={{ background: "none", border: "none", padding: 0, cursor: "pointer", color: "inherit", font: "inherit", textAlign: "start" }}
                        >
                          {String(tk.title)}
                        </button>
                      </td>
                      <td data-label={t("colType")}><Badge>{TASK_TYPE_KEYS[String(tk.task_type)] ? t(TASK_TYPE_KEYS[String(tk.task_type)]) : String(tk.task_type)}</Badge></td>
                      <td data-label={t("colStatus")}><Badge tone={tk.status === "completed" ? "success" : tk.status === "failed" ? "danger" : "warning"}>{TASK_STATUS_KEYS[String(tk.status)] ? t(TASK_STATUS_KEYS[String(tk.status)]) : String(tk.status)}</Badge></td>
                      <td data-label={t("colActions")}>
                        {!TERMINAL.includes(String(tk.status)) && (
                          <Button variant="danger" onClick={(e) => { e.stopPropagation(); setCancelTarget(String(tk.id)); }}>{t("cancel")}</Button>
                        )}
                        {["failed", "expired", "cancelled"].includes(String(tk.status)) && (
                          <Button variant="secondary" onClick={async (e) => { e.stopPropagation(); setError(null); try { await apiFetch(`/tasks/${tk.id}/retry`, { method: "POST" }); await onReload(); } catch (err) { setError(friendlyError(err)); } }}>{t("taskRetry")}</Button>
                        )}
                      </td>
                    </tr>
                    {expanded && (
                      <tr id={`task-detail-${String(tk.id)}`}>
                        <td colSpan={4}>{taskResultView(tk)}<TaskTree taskId={String(tk.id)} /></td>
                      </tr>
                    )}
                  </React.Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
        {tasks.length === 0 && (loading ? <SkeletonList /> : <EmptyState message={t("emptyTasks")} />)}
      </Card>
      <ConfirmDialog
        open={deleteTemplateOpen}
        title={t("confirmSensitiveTitle")}
        message={t("confirmDeleteMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setDeleteTemplateOpen(false)}
        onConfirm={async () => {
          const id = templateId;
          setDeleteTemplateOpen(false);
          if (!id) return;
          setError(null);
          try {
            await apiFetch(`/task-templates/${id}`, { method: "DELETE" });
            setTemplateId("");
            await loadTemplates();
          } catch (err) {
            setError(friendlyError(err));
          }
        }}
      />
      <ConfirmDialog
        open={cancelTarget !== null}
        title={t("confirmSensitiveTitle")}
        message={t("confirmCancelTaskMsg")}
        confirmLabel={t("confirm")}
        cancelLabel={t("cancel")}
        onCancel={() => setCancelTarget(null)}
        onConfirm={async () => {
          if (cancelTarget) {
            const target = cancelTarget;
            // Close first so a failure does not leave the dialog stuck open and
            // the rejection unhandled; surface the error in the page banner.
            setCancelTarget(null);
            setError(null);
            try {
              await apiFetch(`/tasks/${target}/cancel`, { method: "POST", body: JSON.stringify({ reason: "user_cancelled" }) });
            } catch (err) {
              setError(friendlyError(err));
            }
            await onReload();
          }
        }}
      />
    </div>
  );
}

const AGENT_COMPLEXITY_KEYS: Record<string, TranslationKey> = {
  low: "complexityLow",
  medium: "complexityMedium",
  high: "complexityHigh",
};

const AGENT_STATE_KEYS: Record<string, TranslationKey> = {
  queued: "statusQueued",
  running: "statusRunning",
  waiting: "stateWaiting",
  degraded: "stateDegraded",
  stopping: "stateStopping",
  stopped: "stateStopped",
  failed: "statusFailed",
  completed: "statusCompleted",
};

// Backend enums arrive in English; map known values to localized labels and
// fall back to the raw value for anything new so nothing renders blank.
function agentEnumLabel(value: unknown, keys: Record<string, TranslationKey>, t: (key: TranslationKey) => string): string {
  const key = keys[String(value)];
  return key ? t(key) : String(value ?? "");
}

export function AgentsScreen({
  catalog,
  instances,
}: {
  catalog: Record<string, unknown>[];
  instances: Record<string, unknown>[];
}) {
  const { t, lang } = useI18n();
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 16 }}>
      <Card title={t("navAgents")}>
        {catalog.length === 0 && <p className="muted-text">{t("emptyAgentCatalog")}</p>}
        <div className="grid-cards agents-grid">
          {catalog.map((ag) => (
            <div key={String(ag.agent_key)} style={{ background: "var(--bg-elevated)", padding: 14, borderRadius: 8, border: "1px solid var(--border-subtle)" }}>
              <strong dir="auto">{agentDisplayName(ag, lang)}</strong>
              <p style={{ fontSize: 13, color: "var(--text-secondary)" }} dir="auto">{agentResponsibility(ag, lang)}</p>
              <div style={{ display: "flex", gap: 6, flexWrap: "wrap" }}>
                <Badge>{t("agentMaxCost").replace("{n}", localizeNumberText(ag.max_cost_usd, lang))}</Badge>
                <Badge>{agentEnumLabel(ag.default_complexity, AGENT_COMPLEXITY_KEYS, t)}</Badge>
              </div>
            </div>
          ))}
        </div>
      </Card>
      <Card title={t("runningInstances").replace("{n}", localizeDigits(instances.length, lang))}>
        {instances.length === 0 ? <p className="muted-text">{t("emptyInstances")}</p> : instances.map((inst) => (
          <div key={String(inst.id)} style={{ padding: 10, borderBottom: "1px solid var(--border-subtle)" }}>
            <Badge>{agentEnumLabel(inst.state, AGENT_STATE_KEYS, t)}</Badge> <span dir="ltr">{String(inst.id).slice(0, 8)}</span>
          </div>
        ))}
      </Card>
    </div>
  );
}
