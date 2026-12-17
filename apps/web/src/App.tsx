import React, { useCallback, useEffect, useRef, useState, useSyncExternalStore } from "react";
import { SESSION_EXPIRED_EVENT } from "./api/sessionExpiry";
import { bootTimeoutSignal, isAbortError } from "./api/bootTimeout";
import { BootRetry } from "./components/BootRetry";
import { WakingHint } from "./components/WakingHint";
import { apiFetch, apiFetchMe, primeMeCache, clearMeCache, ApiList, friendlyError, ApiClientError, clearSessionHint, hasSessionHint } from "./api/client";
import { StateBanner, Button, Card } from "./components/ui";
import { ChunkBoundary } from "./components/lazy";
import { BottomTabBar, PageHeader, ScreenId, SidebarNav, Topbar } from "./components/chrome";
import { I18nProvider, useI18n } from "./i18n/I18nContext";
import { AuthScreen } from "./screens/AuthScreen";
import { dismissRexPasswordSetup, getRexPasswordSetupState, subscribeRexPasswordSetup } from "./screens/rexPasswordSetupHandoff";
import { probeWithShellDeadline } from "./api/bootShell";
import { localizeDigitsText } from "./screens/digits";

import { PwaInstallPrompt } from "./pwa/InstallPrompt";
import { TranslationKey } from "./i18n/translations";
import { qaItems, qaMode } from "./qaPreview";
import { SCREEN_TITLE_KEY, documentTitleFor } from "./screenTitle";
import { purgeDrafts, setDraftScope } from "./drafts";
import { AUTH_EPOCH_KEY, BROWSER_AUTH_COOKIE, advanceAuthEpoch, captureAuthEpoch, isCurrentAuthEpoch } from "./api/authEpoch";
import { SW_UPDATE_EVENT } from "./pwa/registerServiceWorker";
import { clearShellCaches, readLastReload, shouldAutoReload, stampReload } from "./pwa/autoUpdate";
import { useViewportHeightVars } from "./viewportHeight";
import { Wave8Extras, Wave8Global, Wave8Top } from "./wave8/Wave8";

// Old builds stored drafts under unscoped keys shared by every account on this
// browser. Drop them once at startup and never adopt them into any account.
purgeDrafts(true);
import { captureEvent, identifyUser, resetAnalytics } from "./analytics";

// Rarely opened screens load on demand to keep the first bundle small.
const SubscriberPanels = React.lazy(() => import("./subscriber").then((m) => ({ default: m.SubscriberPanels })));
// The two largest screens are not needed to show the login form, so they load after sign-in.
const ConversationsScreen = React.lazy(() => import("./screens/ConversationsScreen").then((m) => ({ default: m.ConversationsScreen })));
const AuditAndAdminScreens = React.lazy(() => import("./screens/KnowledgeAndGovernanceScreens").then((m) => ({ default: m.AuditAndAdminScreens })));
const BudgetsUsageScreen = React.lazy(() => import("./screens/KnowledgeAndGovernanceScreens").then((m) => ({ default: m.BudgetsUsageScreen })));
const KnowledgeScreen = React.lazy(() => import("./screens/KnowledgeScreen").then((m) => ({ default: m.KnowledgeScreen })));
const MemoryScreen = React.lazy(() => import("./screens/KnowledgeAndGovernanceScreens").then((m) => ({ default: m.MemoryScreen })));
const ToolsAndApprovalsScreen = React.lazy(() => import("./screens/KnowledgeAndGovernanceScreens").then((m) => ({ default: m.ToolsAndApprovalsScreen })));
const AgentsScreen = React.lazy(() => import("./screens/CoreScreens").then((m) => ({ default: m.AgentsScreen })));
const GuideScreen = React.lazy(() => import("./screens/GuideScreens").then((m) => ({ default: m.GuideScreen })));
const SupportScreen = React.lazy(() => import("./screens/GuideScreens").then((m) => ({ default: m.SupportScreen })));
const DashboardScreen = React.lazy(() => import("./screens/CoreScreens").then((m) => ({ default: m.DashboardScreen })));
const ProjectsScreen = React.lazy(() => import("./screens/CoreScreens").then((m) => ({ default: m.ProjectsScreen })));
const TasksScreen = React.lazy(() => import("./screens/CoreScreens").then((m) => ({ default: m.TasksScreen })));
const SocSecurityScreen = React.lazy(() => import("./screens/SocSecurityScreen").then((m) => ({ default: m.SocSecurityScreen })));
const AdminSecurityPanels = React.lazy(() => import("./admin/security").then((m) => ({ default: m.AdminSecurityPanels })));

function DashboardApp() {
  const setup = useSyncExternalStore(subscribeRexPasswordSetup, getRexPasswordSetupState);
  const [setupSignOut, setSetupSignOut] = useState<"idle" | "busy" | "error">("idle");
  const { t, lang } = useI18n();
  useViewportHeightVars();
  const [authenticated, setAuthenticated] = useState(false);
  const [checkingSession, setCheckingSession] = useState(true);
  const [bootFailed, setBootFailed] = useState(false);
  const [sessionExpired, setSessionExpired] = useState(false);
  const [screen, setScreen] = useState<ScreenId>("conversations") // fresh launch = a new empty chat (the home face);
  const [drawerOpen, setDrawerOpen] = useState(false);
  const [chatResetKey, setChatResetKey] = useState(0);
  const [openRequest, setOpenRequest] = useState<{ id: string; key: number } | null>(null);
  const [lastChatId, setLastChatId] = useState<string>(""); // conversation last open ("" = a fresh draft)
  const [convView, setConvView] = useState<"chat" | "list">("chat");
  const [lastLoadedAt, setLastLoadedAt] = useState<Date | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [me, setMe] = useState<Record<string, unknown> | null>(null);
  const meEpoch = useRef<ReturnType<typeof captureAuthEpoch> | null>(null);
  const [projects, setProjects] = useState<Record<string, unknown>[]>([]);
  const [activeProjectId, setActiveProjectId] = useState("");
  const [conversations, setConversations] = useState<Record<string, unknown>[]>([]);
  const [tasks, setTasks] = useState<Record<string, unknown>[]>([]);
  const [agentCatalog, setAgentCatalog] = useState<Record<string, unknown>[]>([]);
  const [agentInstances, setAgentInstances] = useState<Record<string, unknown>[]>([]);
  const [memories, setMemories] = useState<Record<string, unknown>[]>([]);
  const [memoryCursor, setMemoryCursor] = useState<string | null>(null);
  const [documents, setDocuments] = useState<Record<string, unknown>[]>([]);
  const [tools, setTools] = useState<Record<string, unknown>[]>([]);
  const [approvals, setApprovals] = useState<Record<string, unknown>[]>([]);
  const [budget, setBudget] = useState<Record<string, unknown> | null>(null);
  const [usage, setUsage] = useState<Record<string, unknown>[]>([]);
  const [audits, setAudits] = useState<Record<string, unknown>[]>([]);
  const [notifications, setNotifications] = useState<Record<string, unknown>[]>([]);
  const [devices, setDevices] = useState<Record<string, unknown>[]>([]);
  const [integrations, setIntegrations] = useState<Record<string, unknown>[]>([]);
  const [skills, setSkills] = useState<Record<string, unknown>[]>([]);
  const [socAssets, setSocAssets] = useState<Record<string, unknown>[]>([]);
  const [socEvents, setSocEvents] = useState<Record<string, unknown>[]>([]);
  const [socRules, setSocRules] = useState<Record<string, unknown>[]>([]);
  const [socIncidents, setSocIncidents] = useState<Record<string, unknown>[]>([]);

  type Rows = Record<string, unknown>[];
  type Lazy = "tasks" | "catalog" | "instances" | "memory" | "documents" | "tools" | "approvals" | "budget" | "usage" | "audits" | "devices" | "integrations" | "skills" | "socAssets" | "socEvents" | "socRules" | "socIncidents";
  // Only /me, /projects, /conversations and /notifications load at launch; every other
  // endpoint loads the first time a screen needs it (then refreshes with onReload).
  const LAZY: Record<Lazy, { path: string; soft?: boolean; apply: (d: ApiList & Record<string, unknown>) => void }> = {
    tasks: { path: "/tasks", apply: (d) => setTasks(qaItems("tasks", d.items) as Rows) },
    catalog: { path: "/agents/catalog", apply: (d) => setAgentCatalog(d.items) },
    instances: { path: "/agents/instances", apply: (d) => setAgentInstances(d.items) },
    memory: { path: "/memory/search?limit=100", apply: (d) => { setMemories(qaItems("memories", d.items) as Rows); setMemoryCursor(typeof d.next_cursor === "string" ? d.next_cursor : null); } },
    documents: { path: "/documents", apply: (d) => setDocuments(d.items) },
    tools: { path: "/tools", apply: (d) => setTools(d.items) },
    approvals: { path: "/approvals", apply: (d) => setApprovals(qaItems("approvals", d.items) as Rows) },
    budget: { path: "/budgets", apply: (d) => setBudget(d) },
    usage: { path: "/usage", apply: (d) => setUsage(qaItems("usage", d.items) as Rows) },
    audits: { path: "/audit/events", soft: true, apply: (d) => setAudits(qaItems("audits", d.items) as Rows) },
    devices: { path: "/devices", apply: (d) => setDevices(qaItems("devices", d.items) as Rows) },
    integrations: { path: "/integrations", soft: true, apply: (d) => setIntegrations(d.items) },
    skills: { path: "/skills", apply: (d) => setSkills(qaItems("skills", d.items) as Rows) },
    socAssets: { path: "/soc/assets", soft: true, apply: (d) => setSocAssets(d.items) },
    socEvents: { path: "/soc/events", soft: true, apply: (d) => setSocEvents(d.items) },
    socRules: { path: "/soc/rules", soft: true, apply: (d) => setSocRules(d.items) },
    socIncidents: { path: "/soc/incidents", soft: true, apply: (d) => setSocIncidents(d.items) },
  };
  const ACCOUNT_NEEDS: Lazy[] = ["audits", "devices", "integrations", "skills"];
  const SCREEN_NEEDS: Partial<Record<ScreenId, Lazy[]>> = {
    dashboard: ["tasks", "instances", "approvals", "budget", "audits"],
    tasks: ["tasks"],
    agents: ["catalog", "instances"],
    memory: ["memory"],
    knowledge: ["documents"],
    toolsApprovals: ["tools", "approvals"],
    budgets: ["budget", "usage"],
    soc: ["socAssets", "socEvents", "socRules", "socIncidents"],
    audit: ACCOUNT_NEEDS,
    notifications: ACCOUNT_NEEDS,
    admin: ACCOUNT_NEEDS,
    account: ACCOUNT_NEEDS,
    preferences: ACCOUNT_NEEDS,
  };

  // A background refresh (after a send, rename, mark-read, reconnect) that fails must not
  // paint the red banner over data that is already on screen. Only a first load of something
  // and the user's own Retry press surface the error.
  const loadedOnceRef = useRef(false);
  const manualReloadRef = useRef(false);
  const loadedLazyRef = useRef<Set<Lazy>>(new Set());
  const screenRef = useRef<ScreenId>(screen);
  screenRef.current = screen;

  const clearAccountView = useCallback(() => {
    const old = document.getElementById("a30-verified-account");
    if (old) { old.hidden = true; old.style.display = "none"; }
    advanceAuthEpoch();
    clearMeCache();
    setDraftScope("");
    meEpoch.current = null;
    setMe(null);
    setProjects([]); setActiveProjectId(""); setConversations([]); setNotifications([]);
    setTasks([]); setAgentCatalog([]); setAgentInstances([]); setMemories([]); setMemoryCursor(null);
    setDocuments([]); setTools([]); setApprovals([]); setBudget(null); setUsage([]); setAudits([]);
    setDevices([]); setIntegrations([]); setSkills([]); setSocAssets([]); setSocEvents([]); setSocRules([]); setSocIncidents([]);
    setLastChatId(""); setOpenRequest(null); setDrawerOpen(false); setScreen("conversations"); setConvView("chat");
    setLastLoadedAt(null); setLoading(false); setError(null); setBootFailed(false);
    loadedOnceRef.current = false;
    loadedLazyRef.current.clear();
    manualReloadRef.current = false;
    resetAnalytics();
  }, []);

  function validUserId(data: Record<string, unknown>) {
    const id = (data.user as Record<string, unknown> | undefined)?.id;
    return typeof id === "string" && /^[A-Za-z0-9-]+$/.test(id) ? id : "";
  }

  // core=true also refreshes the launch set; names are the lazy endpoints to (re)fetch.
  const runLoad = useCallback(async (core: boolean, names: Lazy[]) => {
    if (!core && names.length === 0) return;
    const epoch = captureAuthEpoch();
    setLoading(true);
    const manual = manualReloadRef.current;
    manualReloadRef.current = false;
    if (manual || (core && !loadedOnceRef.current)) setError(null);
    let firstError: unknown = null;
    const note = (err: unknown, firstTime: boolean) => {
      if (isCurrentAuthEpoch(epoch) && (firstTime || manual) && firstError === null) firstError = err;
    };
    try {
      const jobs: Promise<void>[] = [];
      if (core) {
        jobs.push(
          Promise.all([
            apiFetchMe<Record<string, unknown>>({ force: manual }),
            apiFetch<ApiList>("/projects"),
            apiFetch<ApiList>("/conversations?limit=100"),
            apiFetch<ApiList>("/notifications"),
          ]).then(([meRes, p, c, ntf]) => {
            if (!isCurrentAuthEpoch(epoch)) return;
            const owner = validUserId(meRes);
            if (!owner) throw new Error("Unverified /me identity");
            meEpoch.current = epoch;
            setMe(meRes);
            identifyUser(owner);
            setProjects(p.items);
            setConversations(c.items);
            setNotifications(qaItems("notifications", ntf.items) as Rows);
            loadedOnceRef.current = true;
          }, (err) => note(err, !loadedOnceRef.current)),
        );
      }
      for (const name of names) {
        const def = LAZY[name];
        const firstTime = !loadedLazyRef.current.has(name);
        const req = apiFetch<ApiList & Record<string, unknown>>(def.path);
        jobs.push((def.soft ? req.catch(() => ({ items: [] }) as unknown as ApiList & Record<string, unknown>) : req).then((d) => {
          if (!isCurrentAuthEpoch(epoch)) return;
          def.apply(d);
          loadedLazyRef.current.add(name);
        }, (err) => note(err, firstTime)));
      }
      await Promise.all(jobs);
      if (!isCurrentAuthEpoch(epoch)) return;
      if (core) setLastLoadedAt(new Date());
      if (firstError !== null) setError(friendlyError(firstError));
      else if (manual || core) setError(null);
    } catch (err) {
      if (isCurrentAuthEpoch(epoch)) setError(friendlyError(err));
    } finally {
      if (isCurrentAuthEpoch(epoch)) setLoading(false);
    }
  }, []);

  const loadAll = useCallback(async () => {
    const needed = new Set<Lazy>([...loadedLazyRef.current, ...(SCREEN_NEEDS[screenRef.current] || [])]);
    await runLoad(true, [...needed]);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [runLoad]);

  // Screen change: fetch only what that screen needs and has not loaded yet.
  useEffect(() => {
    if (!authenticated) return;
    const missing = (SCREEN_NEEDS[screen] || []).filter((n) => !loadedLazyRef.current.has(n));
    if (missing.length) void runLoad(false, missing);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [authenticated, screen]);

  useEffect(() => {
    const epoch = captureAuthEpoch();
    (async () => {
      try {
        // W12: no hint cookie and no stored tokens usually means "never logged
        // in", so skip the /me + refresh 401 chain. But on this deployment the
        // web and API are different origins, so the hint cookie is unreadable
        // here and a cookie-only session (stored tokens cleared) is invisible.
        // One quiet always-200 probe covers that case; anything else goes
        // straight to the login screen with zero 401s.
        if (!hasSessionHint()) {
          const state = await probeWithShellDeadline(
            () => apiFetch<{ authenticated?: boolean }>("/auth/session-state", undefined, false).catch(() => null),
            () => { if (isCurrentAuthEpoch(epoch)) setCheckingSession(false); },
          );
          if (!isCurrentAuthEpoch(epoch)) return;
          if (!state?.authenticated) {
            setAuthenticated(false);
            return;
          }
        }
        const boot = bootTimeoutSignal();
        try {
          const identity = await apiFetch<Record<string, unknown>>("/me", { signal: boot.signal });
          if (!isCurrentAuthEpoch(epoch)) return;
          if (!validUserId(identity)) throw new Error("Unverified /me identity");
          primeMeCache(identity);
          meEpoch.current = epoch;
          setMe(identity);
        } finally {
          boot.clear();
        }
        setAuthenticated(true);
      } catch (err) {
        if (!isCurrentAuthEpoch(epoch)) return;
        // A 401 means the hint was stale (session expired elsewhere): drop it
        // so the next boot skips straight to the login screen. Network errors
        // keep the hint so the next visit retries.
        if (err instanceof ApiClientError && err.status === 401) clearSessionHint();
        // Network failure with a saved session (offline, free-tier cold start):
        // offer a retry instead of dropping a signed-in user on the login form.
        // A 5xx on /me (free-tier API waking up, 502/503 from the host) is the same situation: the session is
        // probably fine, so offer Retry instead of silently showing the login form.
        if (((err instanceof ApiClientError && (err.code === "NETWORK_ERROR" || err.status >= 500)) || isAbortError(err)) && hasSessionHint()) setBootFailed(true);
        setAuthenticated(false);
      } finally {
        if (isCurrentAuthEpoch(epoch)) setCheckingSession(false);
      }
    })();
  }, []);

  useEffect(() => {
    if (authenticated) {
      loadAll();
    }
  }, [authenticated, loadAll]);

  useEffect(() => {
    const currentIsActive = projects.some(
      (project) => String(project.id) === activeProjectId && String(project.status || "active") === "active",
    );
    if (!currentIsActive) {
      const firstActive = projects.find((project) => String(project.status || "active") === "active");
      setActiveProjectId(firstActive ? String(firstActive.id) : "");
    }
  }, [projects, activeProjectId]);

  useEffect(() => {
    if (authenticated) captureEvent("app_screen_viewed", { screen });
  }, [authenticated, screen]);

  useEffect(() => {
    if (!drawerOpen) return undefined;
    const root = document.documentElement;
    const prev = root.style.overflow;
    root.style.overflow = "hidden";
    const opener = document.activeElement instanceof HTMLElement ? document.activeElement : null;
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setDrawerOpen(false);
        // Return focus to whatever opened the drawer (hamburger or tab-bar button).
        window.setTimeout(() => opener?.focus(), 0);
      }
    };
    const onResize = () => {
      if (window.innerWidth > 768) setDrawerOpen(false);
    };
    document.addEventListener("keydown", onKey);
    window.addEventListener("resize", onResize);
    return () => {
      root.style.overflow = prev;
      document.removeEventListener("keydown", onKey);
      window.removeEventListener("resize", onResize);
    };
  }, [drawerOpen]);

  // Tab/PWA title follows the screen, so history and the app switcher say where you are.
  useEffect(() => {
    window.dispatchEvent(new CustomEvent("a30:auth", { detail: authenticated }));
  }, [authenticated]);
  useEffect(() => {
    document.title = documentTitleFor(authenticated, screen, t);
  }, [authenticated, screen, t]);

  // W18 + auto-update (v2 marker): a new build was detected (new worker took over, or the server's
  // index.html points at a newer bundle). Reload once with a short "updating" note,
  // loop-protected by a sessionStorage cooldown; inside the cooldown fall back to the
  // manual banner so a bad deploy cannot loop the phone.
  const [updateReady, setUpdateReady] = useState(false);
  const [autoUpdating, setAutoUpdating] = useState(false);
  useEffect(() => {
    const on = () => {
      if (shouldAutoReload(Date.now(), readLastReload(window.sessionStorage))) {
        stampReload(window.sessionStorage);
        setAutoUpdating(true);
        void clearShellCaches().finally(() => {
          window.setTimeout(() => window.location.reload(), 700);
        });
      } else {
        setUpdateReady(true);
      }
    };
    window.addEventListener(SW_UPDATE_EVENT, on);
    return () => window.removeEventListener(SW_UPDATE_EVENT, on);
  }, []);

  // Connectivity: show a banner while offline, and refresh data when it returns.
  const [online, setOnline] = useState(typeof navigator === "undefined" ? true : navigator.onLine);
  useEffect(() => {
    const up = () => {
      setOnline(true);
      if (authenticated) void loadAll();
    };
    const down = () => setOnline(false);
    window.addEventListener("online", up);
    window.addEventListener("offline", down);
    return () => {
      window.removeEventListener("online", up);
      window.removeEventListener("offline", down);
    };
  }, [authenticated, loadAll]);

  useEffect(() => {
    const onExpired = () => {
      const wasVerified = meEpoch.current && isCurrentAuthEpoch(meEpoch.current);
      clearAccountView();
      if (wasVerified) advanceAuthEpoch(true);
      clearSessionHint();
      setSessionExpired(true);
      setAuthenticated(false);
      setCheckingSession(false);
    };
    const revalidate = async () => {
      clearAccountView();
      const epoch = captureAuthEpoch();
      setCheckingSession(true);
      setAuthenticated(false);
      const timeout = bootTimeoutSignal();
      try {
        const identity = await apiFetch<Record<string, unknown>>("/me", { signal: timeout.signal }, false);
        if (!isCurrentAuthEpoch(epoch)) return;
        if (!validUserId(identity)) throw new Error("Unverified /me identity");
        meEpoch.current = epoch;
        setMe(identity);
        primeMeCache(identity);
        setAuthenticated(true);
      } catch (err) {
        if (isCurrentAuthEpoch(epoch) && (!(err instanceof ApiClientError) || err.status !== 401)) setBootFailed(true);
      } finally {
        timeout.clear();
        if (isCurrentAuthEpoch(epoch)) setCheckingSession(false);
      }
    };
    const onStorage = (event: StorageEvent) => {
      if (event.key === AUTH_EPOCH_KEY || event.key === null) void revalidate();
    };
    const cookieEvents = typeof cookieStore !== "undefined" ? cookieStore : null;
    const onCookieChange = (event: CookieChangeEvent) => {
      const verified = meEpoch.current;
      if (verified && !isCurrentAuthEpoch(verified) &&
          [...event.changed, ...event.deleted].some((cookie) => cookie.name === BROWSER_AUTH_COOKIE)) void revalidate();
    };
    const onPageHide = (event: PageTransitionEvent) => {
      if (!event.persisted) return;
      const old = document.getElementById("a30-verified-account");
      if (old) { old.hidden = true; old.style.display = "none"; }
      // Freeze old callbacks before the browser parks this document in BFCache.
      advanceAuthEpoch();
      setDraftScope("");
    };
    const onPageShow = (event: PageTransitionEvent) => { if (event.persisted) void revalidate(); };
    window.addEventListener(SESSION_EXPIRED_EVENT, onExpired);
    window.addEventListener("storage", onStorage);
    cookieEvents?.addEventListener("change", onCookieChange);
    window.addEventListener("pagehide", onPageHide);
    window.addEventListener("pageshow", onPageShow);
    return () => {
      window.removeEventListener(SESSION_EXPIRED_EVENT, onExpired);
      window.removeEventListener("storage", onStorage);
      cookieEvents?.removeEventListener("change", onCookieChange);
      window.removeEventListener("pagehide", onPageHide);
      window.removeEventListener("pageshow", onPageShow);
    };
  }, [clearAccountView]);

  async function handleLogout() {
    clearAccountView();
    setCheckingSession(true);
    setAuthenticated(false);
    try {
      await apiFetch("/auth/logout", { method: "POST" });
    } finally {
      setCheckingSession(false);
    }
  }

  if (checkingSession) {
    return (
      <div style={{ minHeight: "calc(var(--vh, 1vh) * 100)", display: "flex", alignItems: "center", justifyContent: "center" }}>
        <div style={{ textAlign: "center" }}>
          <p style={{ color: "var(--text-secondary)" }}>{t("loadingSession")}</p>
          <WakingHint active />
        </div>
      </div>
    );
  }

  if (authenticated && import.meta.env.VITE_REX_PRIVATE_PILOT === "1" && setup.kind === "valid") {
    return <main className="main-content" id="main-content" tabIndex={-1} style={{ minHeight: "calc(var(--vh, 1vh) * 100)", display: "grid", placeItems: "center", padding: 24 }}>
      <div style={{ width: "100%", maxWidth: 440 }}><Card className="login-card">
      <h1>{t("authResetTitle")}</h1>
      <p>{lang === "ar" ? "في جلسة مفتوحة. سجّل خروجك أول إذا بدك تكمل إعداد كلمة السر." : "This tab is signed in. Sign out first to continue password setup."}</p>
      {setupSignOut === "error" && <StateBanner tone="error" message={t("offlineRetry")} />}
      <div style={{ display: "flex", flexWrap: "wrap", gap: 8 }}>
      <Button disabled={setupSignOut === "busy"} onClick={async () => {
        setSetupSignOut("busy");
        try {
          await apiFetch("/auth/logout", { method: "POST" });
          clearAccountView();
          setAuthenticated(false);
          setSetupSignOut("idle");
        } catch { setSetupSignOut("error"); }
      }}>{t("logout")}</Button>
      <Button disabled={setupSignOut === "busy"} onClick={() => { dismissRexPasswordSetup(); setSetupSignOut("idle"); }}>
        {lang === "ar" ? "رجوع للمحادثة" : "Back to chat"}
      </Button>
      </div>
      </Card></div>
    </main>;
  }

  if (!authenticated && bootFailed) return <BootRetry onRetry={() => window.location.reload()} />;

  if (!authenticated) {
    return <AuthScreen sessionExpired={sessionExpired} onAuthenticated={() => { clearAccountView(); setSessionExpired(false); setAuthenticated(true); }} />;
  }

  // No signed-in content is rendered while account identity is unknown or stale.
  if (!me || !meEpoch.current || !isCurrentAuthEpoch(meEpoch.current) || !validUserId(me)) {
    return error ? <BootRetry onRetry={() => window.location.reload()} /> :
      <div role="status">{t("loadingSession")}</div>;
  }

  const inActiveProject = (items: Record<string, unknown>[]) => items.filter((item) => {
    const projectId = item.project_id;
    return projectId === undefined || projectId === null || String(projectId) === activeProjectId;
  });
  const activeTasks = inActiveProject(tasks);
  const activeConversations = inActiveProject(conversations);
  const activeAgentCatalog = inActiveProject(agentCatalog);
  const activeAgentInstances = inActiveProject(agentInstances);
  const activeMemories = inActiveProject(memories);
  // B041: the memory list is paged by the server (100 per page); this appends the next page.
  const loadMoreMemories = async () => {
    if (memoryCursor === null) return;
    const epoch = captureAuthEpoch();
    const d = await apiFetch<ApiList & Record<string, unknown>>(`/memory/search?limit=100&cursor=${encodeURIComponent(memoryCursor)}`);
    if (!isCurrentAuthEpoch(epoch)) return;
    setMemories((prev) => {
      const seen = new Set(prev.map((m) => String(m.id)));
      return [...prev, ...(qaItems("memories", d.items) as Rows).filter((m) => !seen.has(String(m.id)))];
    });
    setMemoryCursor(typeof d.next_cursor === "string" ? d.next_cursor : null);
  };
  const activeDocuments = inActiveProject(documents);
  const activeApprovals = inActiveProject(approvals);
  const activeProjects = projects.filter((project) => String(project.status || "active") === "active");


  const meUser = (me?.user as Record<string, unknown> | undefined) || {};
  // Scope composer drafts to this account before any child reads them.
  setDraftScope(String(meUser.id || ""));
  const displayName = String(meUser.display_name || meUser.email || "");
  const email = String(meUser.email || "");
  const unreadCount = notifications.filter((n) => !n.read_at && !n.silenced).length; // M8: quiet-hours items do not count
  const activeProject = activeProjects.find((project) => String(project.id) === activeProjectId);

  const selectScreen = (id: ScreenId) => {
    // The conversations tab RESUMES the chat the user was last in. A fresh chat only comes from a fresh
    // launch (initial state) or the explicit new-chat action (startNewChat).
    if (id === "conversations") {
      if (!(screen === "conversations" && convView === "chat")) {
        setOpenRequest((prev) => (lastChatId ? { id: lastChatId, key: (prev?.key ?? 0) + 1 } : null));
      }
    } else {
      setOpenRequest(null); // a stale "open this conversation" request must not hijack a later visit
    }
    setScreen(id);
    setDrawerOpen(false);
  };

  // Explicit new-chat action (header +, list +, sidebar): the only way to a fresh chat after launch.
  const startNewChat = () => {
    setChatResetKey((k) => k + 1);
    setOpenRequest(null);
    setLastChatId("");
    setScreen("conversations");
    setDrawerOpen(false);
  };

  // Choosing a specific conversation (sidebar recent list) opens THAT conversation, never a fresh chat.
  const openChat = (id: string) => {
    setOpenRequest((prev) => ({ id, key: (prev?.key ?? 0) + 1 }));
    setScreen("conversations");
    setDrawerOpen(false);
  };
  // The drawer shows only the single most recent conversation ("last open chat");
  // the rest unfolds inline under "show more" (allChats).
  const recentChats = activeConversations
    .filter((c) => String(c.last_message || "").length > 0)
    .slice(0, 1)
    .map((c) => ({ id: String(c.id), title: String(c.title || "").trim() || t("newChat") }));
  const allChats = activeConversations.map((c) => ({ id: String(c.id), title: String(c.title || "").trim() || t("newChat") }));

  const hour = new Date().getHours();
  const greetingKey = hour >= 5 && hour < 12 ? "greetingMorning" : hour >= 12 && hour < 18 ? "greetingAfternoon" : "greetingEvening"; // 00:00-04:59 counts as evening/night
  const firstName = displayName.trim().split(/\s+/)[0] || "";
  const pad = (n: number) => String(n).padStart(2, "0");
  const lastUpdatedText = lastLoadedAt ? `${t("lastUpdated")} ${localizeDigitsText(`${pad(lastLoadedAt.getHours())}:${pad(lastLoadedAt.getMinutes())}`, lang)}` : "";
  const dashboardSubtitle = [activeProject ? String(activeProject.name) : "", lastUpdatedText].filter(Boolean).join(" · ");
  const screenTitleKey = SCREEN_TITLE_KEY;

  const immersive = (screen === "conversations" || screen === "history") && convView === "chat";

  return (
    <div id="a30-verified-account" key={meEpoch.current.local} className={`app-shell${immersive ? " chat-immersive" : ""}`}>
      <a
        className="skip-link"
        href="#main-content"
        onClick={(e) => {
          e.preventDefault();
          document.getElementById("main-content")?.focus();
        }}
      >
        {t("skipToContent")}
      </a>
      <Topbar
        projects={activeProjects}
        activeProjectId={activeProjectId}
        onSelectProject={setActiveProjectId}
        unreadCount={unreadCount}
        onBell={() => selectScreen("notifications")}
        onRefresh={loadAll}
        onOpenDrawer={() => setDrawerOpen(true)}
        displayName={displayName}
        email={email}
        onAccount={() => selectScreen("account")}
        onNavigate={(id) => selectScreen(id)}
        onLogout={handleLogout}
      />

      <div className="workspace-body">
        <SidebarNav screen={screen} onSelect={selectScreen} open={drawerOpen} onClose={() => setDrawerOpen(false)} recentChats={recentChats} allChats={allChats} onOpenChat={openChat} onNewChat={startNewChat} />

        <main className="main-content" id="main-content" tabIndex={-1}>
          {!online && <StateBanner tone="error" message={t("offlineBanner")} />}
          {updateReady && <StateBanner tone="info" message={t("swUpdateReady")} onRetry={() => window.location.reload()} retryLabel={t("swUpdateReload")} />}
          {autoUpdating && (
            <div className="update-modal-wrap">
              <div className="update-modal-backdrop" aria-hidden="true" />
              <div className="update-modal" role="alertdialog" aria-label={t("newUpdate")}>
                <strong className="update-modal-title">{t("newUpdate")}</strong>
                <span>{t("updatingApp")}</span>
              </div>
            </div>
          )}
          {qaMode() && <StateBanner tone="info" message={t("qaPreviewBanner").replace("{mode}", String(qaMode()))} />}
          {error && <StateBanner tone="error" message={error} onRetry={() => { manualReloadRef.current = true; void loadAll(); }} retryLabel={t("retry")} />}
          {loading && !immersive && <StateBanner tone="info" message={t("loadingData")} />}

          <PageHeader
            title={screen === "dashboard" ? `${t(greetingKey)}${firstName ? (lang === "ar" ? "، " : ", ") + firstName : ""}` : t(screenTitleKey[screen])}
            subtitle={screen === "dashboard" ? dashboardSubtitle : undefined}
            extraActions={screen === "dashboard" ? <Button onClick={() => setScreen("tasks")}>+ {t("newTask")}</Button> : undefined}
          />
          <Wave8Top screen={screen} userId={String(meUser.id || "")} onSelect={selectScreen} />
          <ChunkBoundary message={t("chunkLoadFailed")} retryLabel={t("retry")}>
          <React.Suspense fallback={<StateBanner tone="info" message={t("loadingData")} />}>
          {screen === "dashboard" && (
            <DashboardScreen
              loading={lastLoadedAt === null && !error}
              projects={projects}
              agents={activeAgentInstances}
              tasks={activeTasks}
              approvals={activeApprovals}
              budget={budget}
              audits={audits}
              onReload={loadAll}
              onGoToApprovals={() => setScreen("toolsApprovals")}
            />
          )}
          {screen === "projects" && (
            <ProjectsScreen projects={projects} activeProjectId={activeProjectId} onSelectProject={setActiveProjectId} onReload={loadAll} />
          )}
          {(screen === "conversations" || screen === "history") && (
            <ConversationsScreen
              key={`conv-${String(meUser.id || "anon")}`}
              projectId={activeProjectId}
              conversations={activeConversations}
              onReload={loadAll}
              startView={screen === "history" ? "list" : "chat"}
              resetKey={chatResetKey}
              onViewChange={setConvView}
              openRequest={openRequest}
              onActiveChat={setLastChatId}
              onNewChatRequest={startNewChat}
              onMakeSkill={() => setScreen("admin")}
              loading={loading}
            />
          )}
          {screen === "mySpace" && (
            <ChunkBoundary message={t("chunkLoadFailed")} retryLabel={t("retry")}>
              <React.Suspense fallback={<StateBanner tone="info" message={t("loadingData")} />}>
                <SubscriberPanels />
              </React.Suspense>
            </ChunkBoundary>
          )}
          {screen === "guide" && <GuideScreen />}
          {screen === "support" && <SupportScreen />}
          {screen === "tasks" && <TasksScreen projectId={activeProjectId} tasks={activeTasks} onReload={loadAll} loading={loading} />}
          {screen === "agents" && <AgentsScreen catalog={activeAgentCatalog} instances={activeAgentInstances} />}
          {screen === "memory" && <MemoryScreen projectId={activeProjectId} memories={activeMemories} onReload={loadAll} loading={loading} hasMore={memoryCursor !== null} onLoadMore={loadMoreMemories} />}
          {screen === "knowledge" && <KnowledgeScreen projectId={activeProjectId} documents={activeDocuments} onReload={loadAll} loading={loading} />}
          {screen === "toolsApprovals" && <ToolsAndApprovalsScreen tools={tools} approvals={activeApprovals} onReload={loadAll} />}
          {screen === "budgets" && <BudgetsUsageScreen budget={budget} usage={usage} onReload={loadAll} />}
          {screen === "soc" && (
            <ChunkBoundary message={t("chunkLoadFailed")} retryLabel={t("retry")}>
              <React.Suspense fallback={<StateBanner tone="info" message={t("loadingData")} />}>
                <SocSecurityScreen assets={socAssets} events={socEvents} rules={socRules} incidents={socIncidents} onReload={loadAll} />
                <AdminSecurityPanels />
              </React.Suspense>
            </ChunkBoundary>
          )}
          {(screen === "audit" || screen === "notifications" || screen === "admin" || screen === "account" || screen === "preferences") && (
            <AuditAndAdminScreens
              mode={screen}
              audits={audits}
              notifications={notifications}
              devices={devices}
              integrations={integrations}
              skills={skills}
              me={me}
              onReload={loadAll}
            />
          )}
          </React.Suspense>
          </ChunkBoundary>
          <Wave8Extras screen={screen} projectId={activeProjectId} documents={activeDocuments} onReload={loadAll} />
        </main>
      </div>
      <Wave8Global screen={screen} projectId={activeProjectId} onSelect={selectScreen} onNewChat={startNewChat} onSaved={loadAll} />
      <BottomTabBar screen={screen} onSelect={selectScreen} onOpenDrawer={() => setDrawerOpen(true)} />
    </div>
  );
}

function FreezeNotice() {
  const { t, lang } = useI18n();
  const [frozen, setFrozen] = useState(false);
  useEffect(() => {
    let alive = true;
    const base = (import.meta.env.VITE_API_URL || "/api/v1").replace(/\/+$/, "");
    fetch(`${base}/public/status`)
      .then((r) => (r.ok ? r.json() : null))
      .then((j) => {
        if (alive && j && j.data && j.data.frozen === true) setFrozen(true);
      })
      .catch(() => undefined);
    return () => {
      alive = false;
    };
  }, []);
  if (!frozen) return null;
  return (
    <div
      role="status"
      dir={lang === "ar" ? "rtl" : "ltr"}
      lang={lang}
      data-testid="freeze-notice"
      style={{
        position: "relative",
        zIndex: 30,
        padding: "12px 16px",
        textAlign: "center",
        fontWeight: 600,
        background: "var(--banner-bg)",
        color: "var(--banner-text)",
        borderBottom: "1px solid var(--banner-border)",
      }}
    >
      {import.meta.env.VITE_REX_PRIVATE_PILOT === "1"
        ? (lang === "ar" ? "نسخة تجريبية خاصة" : "Private pilot")
        : t("freezeNotice")}
    </div>
  );
}

export default function App() {
  return (
    <I18nProvider>
      <FreezeNotice />
      <DashboardApp />
      <PwaInstallPrompt />
    </I18nProvider>
  );
}
