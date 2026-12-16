import React, { useEffect, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nContext";
import { TranslationKey } from "../i18n/translations";
import { Button } from "./ui";
import { useFocusTrap } from "./focus";
import { nextNavIndex } from "./keys";
import { ShortcutHelp } from "./ShortcutHelp";
import { localizeDigits } from "../screens/digits";
import * as I from "./icons";

export type ScreenId =
  | "dashboard"
  | "mySpace"
  | "projects"
  | "conversations"
  | "history"
  | "tasks"
  | "agents"
  | "memory"
  | "knowledge"
  | "toolsApprovals"
  | "budgets"
  | "audit"
  | "notifications"
  | "admin"
  | "account"
  | "soc"
  | "preferences"
  | "guide"
  | "support";

type NavItem = { id: ScreenId; labelKey: TranslationKey; icon: React.ReactNode };
type NavGroup = { labelKey: TranslationKey; items: NavItem[] };

export const NAV_GROUPS: NavGroup[] = [
  { labelKey: "navGroupMain", items: [
      { id: "dashboard", labelKey: "navDashboard", icon: <I.IconDashboard /> },
      { id: "mySpace", labelKey: "navMySpace", icon: <I.IconUser /> },
    ],
  },
  {
    labelKey: "navGroupWork",
    items: [
      { id: "projects", labelKey: "navProjects", icon: <I.IconFolder /> },
      { id: "conversations", labelKey: "navConversations", icon: <I.IconChat /> },
      { id: "history", labelKey: "navChatHistory", icon: <I.IconAudit /> },
      { id: "tasks", labelKey: "navTasks", icon: <I.IconTask /> },
      { id: "agents", labelKey: "navAgents", icon: <I.IconAgents /> },
    ],
  },
  {
    labelKey: "navGroupKnowledge",
    items: [
      { id: "memory", labelKey: "navMemory", icon: <I.IconMemory /> },
      { id: "knowledge", labelKey: "navKnowledge", icon: <I.IconKnowledge /> },
    ],
  },
  {
    labelKey: "navGroupSystem",
    items: [
      { id: "toolsApprovals", labelKey: "navToolsApprovals", icon: <I.IconTools /> },
      { id: "budgets", labelKey: "navBudgets", icon: <I.IconBudget /> },
      { id: "soc", labelKey: "navSoc", icon: <I.IconShield /> },
      { id: "audit", labelKey: "navAudit", icon: <I.IconAudit /> },
      { id: "notifications", labelKey: "navNotifications", icon: <I.IconBell /> },
    ],
  },
];

export const PINNED_NAV: NavItem[] = [
  { id: "admin", labelKey: "navAdmin", icon: <I.IconDevices /> },
  { id: "account", labelKey: "navAccount", icon: <I.IconUser /> },
  { id: "preferences", labelKey: "navPreferences", icon: <I.IconGear /> },
];

export function UserMenu({
  displayName,
  email,
  onAccount,
  onNavigate,
  onLogout,
  compactOnMobile = true,
}: {
  displayName: string;
  email: string;
  onAccount: () => void;
  onNavigate?: (id: ScreenId) => void;
  onLogout: () => void;
  compactOnMobile?: boolean;
}) {
  const { t, lang, setLang, theme, setTheme } = useI18n();
  const [open, setOpen] = useState(false);
  const rootRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (event: MouseEvent | TouchEvent) => {
      if (rootRef.current && !rootRef.current.contains(event.target as Node)) setOpen(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        setOpen(false);
        // The focused menu item unmounts with the panel; return focus to the
        // trigger so keyboard users are not dropped to <body>.
        triggerRef.current?.focus();
      }
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("touchstart", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("touchstart", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [open]);

  useEffect(() => {
    // Move focus into the menu when it opens so keyboard users land on the first item.
    if (!open) return;
    const first = rootRef.current?.querySelector<HTMLElement>('[role^="menuitem"]');
    first?.focus();
  }, [open]);

  const initial = (displayName.trim()[0] || "?").toUpperCase();
  const otherLang = lang === "ar" ? "EN" : "عربي";

  return (
    <div
      className="user-menu-root"
      ref={rootRef}
      onBlur={(event) => {
        // Tabbing out of the open menu closes it instead of leaving it hanging open.
        const next = event.relatedTarget as Node | null;
        if (open && next && rootRef.current && !rootRef.current.contains(next)) setOpen(false);
      }}
    >
      <button
        type="button"
        ref={triggerRef}
        className="user-chip"
        aria-haspopup="menu"
        aria-expanded={open}
        aria-label={displayName}
        data-testid="user-menu"
        onClick={() => setOpen((v) => !v)}
      >
        <span className="avatar" aria-hidden="true">{initial}</span>
        <span className={compactOnMobile ? "user-chip-name" : undefined}>{displayName.split(" ")[0]}</span>
        <I.IconCaret />
      </button>
      {open && (
        <div className="user-menu-panel" role="menu">
          <div className="user-menu-head">
            <div className="user-menu-name">{displayName}</div>
            {email && <div className="user-menu-email" dir="ltr">{email}</div>}
          </div>
          <button
            type="button"
            role="menuitemcheckbox"
            aria-checked={theme === "night"}
            className="user-menu-item"
            data-testid="theme-toggle"
            onClick={() => setTheme(theme === "night" ? "day" : "night")}
          >
            <I.IconMoon />
            <span className="user-menu-label">{t("themeToggleToNight")}</span>
            <span className={`switch ${theme === "night" ? "on" : ""}`} aria-hidden="true"><span className="switch-knob" /></span>
          </button>
          <button
            type="button"
            role="menuitem"
            className="user-menu-item"
            onClick={() => {
              setLang(lang === "ar" ? "en" : "ar");
              setOpen(false);
            }}
          >
            <I.IconGlobe />
            <span className="user-menu-label">{t("menuLanguage")}</span>
            <span className="user-menu-value">{otherLang}</span>
          </button>
          <button
            type="button"
            role="menuitem"
            className="user-menu-item"
            onClick={() => {
              setOpen(false);
              onAccount();
            }}
          >
            <I.IconUser />
            <span className="user-menu-label">{t("navAccount")}</span>
          </button>
          <button type="button" role="menuitem" className="user-menu-item" onClick={() => { setOpen(false); onNavigate?.("guide"); }}>
            <I.IconKnowledge />
            <span className="user-menu-label">{t("navGuide")}</span>
          </button>
          <button type="button" role="menuitem" className="user-menu-item" onClick={() => { setOpen(false); onNavigate?.("support"); }}>
            <I.IconChat />
            <span className="user-menu-label">{t("navSupport")}</span>
          </button>
          <div className="user-menu-sep" />
          <button
            type="button"
            role="menuitem"
            className="user-menu-item danger"
            onClick={() => {
              setOpen(false);
              onLogout();
            }}
          >
            <I.IconLogout />
            <span className="user-menu-label">{t("logout")}</span>
          </button>
        </div>
      )}
    </div>
  );
}

export function Topbar({
  projects,
  activeProjectId,
  onSelectProject,
  unreadCount,
  onBell,
  onRefresh,
  onOpenDrawer,
  displayName,
  email,
  onAccount,
  onNavigate,
  onLogout,
}: {
  projects: Record<string, unknown>[];
  activeProjectId: string;
  onSelectProject: (id: string) => void;
  unreadCount: number;
  onBell: () => void;
  onRefresh: () => void;
  onOpenDrawer: () => void;
  displayName: string;
  email: string;
  onAccount: () => void;
  onNavigate?: (id: ScreenId) => void;
  onLogout: () => void;
}) {
  const { t, lang } = useI18n();
  return (
    <header className="topbar">
      <div className="topbar-side">
        <button type="button" className="icon-btn mobile-only" aria-label={t("tabMenu")} onClick={onOpenDrawer}>
          <I.IconMenu width={18} height={18} />
        </button>
        <strong className="brand topbar-brand">{t("appShortTitle")}</strong>
        <select
          className="project-pill"
          aria-label={t("projectSelect")}
          value={activeProjectId}
          disabled={projects.length === 0}
          onChange={(event) => onSelectProject(event.target.value)}
        >
          {projects.length === 0 && <option value="">{t("noProjects")}</option>}
          {projects.map((project) => (
            <option key={String(project.id)} value={String(project.id)}>{String(project.name)}</option>
          ))}
        </select>
      </div>
      <div className="topbar-side">
        <ShortcutHelp />
        <button type="button" className="icon-btn refresh-btn" aria-label={t("refresh")} title={t("refresh")} onClick={onRefresh}>
          <I.IconRefresh width={18} height={18} />
        </button>
        <button
          type="button"
          className="icon-btn bell-btn"
          aria-label={unreadCount > 0 ? t("notifBellUnread").replace("{n}", localizeDigits(unreadCount, lang)) : t("navNotifications")}
          onClick={onBell}
        >
          <I.IconBell width={18} height={18} />
          {unreadCount > 0 && <span className="bell-badge" aria-hidden="true">{bellBadgeText(unreadCount, lang)}</span>}
        </button>
        <UserMenu displayName={displayName} email={email} onAccount={onAccount} onNavigate={onNavigate} onLogout={onLogout} />
      </div>
    </header>
  );
}

// Unread badge text: capped at 99+, digits follow the UI language.
export function bellBadgeText(count: number, lang: string): string {
  return count > 99 ? `${localizeDigits(99, lang)}+` : localizeDigits(count, lang);
}

export type RecentChat = { id: string; title: string };

export function SidebarNav({
  screen,
  onSelect,
  open,
  onClose,
  recentChats = [],
  allChats = [],
  onOpenChat,
  onNewChat,
}: {
  screen: ScreenId;
  onSelect: (id: ScreenId) => void;
  open: boolean;
  onClose: () => void;
  recentChats?: RecentChat[];
  allChats?: RecentChat[];
  onOpenChat?: (id: string) => void;
  onNewChat?: () => void;
}) {
  const { t } = useI18n();
  const asideRef = React.useRef<HTMLElement>(null);
  // the owner (2026-12-05): the chat rows nest under "سجل المحادثات" (expand/collapse),
  // and "show more" unfolds the full conversation list inline, no page navigation.
  // B004: the expanded state survives reloads via localStorage.
  const HISTORY_OPEN_KEY = "a30-drawer-history-open";
  const [historyOpen, setHistoryOpenState] = useState(() => {
    try {
      return window.localStorage.getItem(HISTORY_OPEN_KEY) === "1";
    } catch {
      return false;
    }
  });
  const setHistoryOpen = (open: boolean) => {
    setHistoryOpenState(open);
    try {
      window.localStorage.setItem(HISTORY_OPEN_KEY, open ? "1" : "0");
    } catch {
      // Storage unavailable (private mode): the toggle still works for the session.
    }
  };
  const [showAll, setShowAll] = useState(false);
  // Mobile drawer: focus moves in, Tab wraps, focus returns to the menu button on close.
  useFocusTrap(open, () => asideRef.current, onClose, ".drawer-head .icon-btn");
  // The fixed PWA install banner sits above the drawer and would cover its last items
  // (Language / Theme). A body flag lets the stylesheet hide it while the drawer is open.
  useEffect(() => {
    if (!open) return undefined;
    document.body.setAttribute("data-drawer-open", "true");
    return () => document.body.removeAttribute("data-drawer-open");
  }, [open]);
  // Arrow/Home/End move focus between sidebar items; Tab stays native (every item is a tab stop).
  const onNavKeyDown = (e: React.KeyboardEvent<HTMLElement>) => {
    const items = Array.from(asideRef.current?.querySelectorAll<HTMLButtonElement>("button.nav-item") ?? []);
    const next = nextNavIndex(e, items.indexOf(document.activeElement as HTMLButtonElement), items.length);
    if (next === null) return;
    e.preventDefault();
    items[next].focus();
  };
  const renderItem = (item: NavItem) => (
    <button
      key={item.id}
      type="button"
      className={`nav-item ${screen === item.id ? "active" : ""}`}
      aria-current={screen === item.id ? "page" : undefined}
      onClick={() => onSelect(item.id)}
    >
      {item.icon}
      <span>{t(item.labelKey)}</span>
    </button>
  );
  // "سجل المحادثات" is a disclosure parent: tap expands/collapses the chat rows under it.
  const renderHistory = (item: NavItem, onOpenChat: (id: string) => void, onNewChat: () => void) => (
    <div key={item.id} className="nav-history-group">
      <button
        type="button"
        className={`nav-item nav-history-toggle ${screen === item.id ? "active" : ""}`}
        aria-expanded={historyOpen}
        onClick={() => setHistoryOpen(!historyOpen)}
      >
        {item.icon}
        <span>{t(item.labelKey)}</span>
        <I.IconCaret width={14} height={14} className={`nav-caret ${historyOpen ? "nav-caret-open" : ""}`} />
      </button>
      {historyOpen && (
        <div className="nav-sub" data-testid="recent-chats">
          <button type="button" className="nav-item nav-new-chat" onClick={onNewChat}>
            <span aria-hidden="true">+</span>
            <span>{t("newChat")}</span>
          </button>
          {recentChats[0] && (
            <button type="button" className="nav-item nav-recent" onClick={() => onOpenChat(recentChats[0].id)}>
              <I.IconChat width={16} height={16} />
              <span>{t("lastOpenChat")}</span>
            </button>
          )}
          <button type="button" className="nav-item nav-recent" aria-expanded={showAll} onClick={() => setShowAll((v) => !v)}>
            <I.IconAudit width={16} height={16} />
            <span>{t("showMore")}</span>
          </button>
          {showAll && (
            // B005: the boot fetch takes up to 100 conversations; render them in a
            // 30-row-high scroll region instead of an uncapped list that pushes the
            // drawer's Language/Theme items off a small screen.
            <div className="nav-all-scroll" data-testid="nav-all-scroll">
              {allChats.map((chat) => (
                <button key={chat.id} type="button" className="nav-item nav-recent nav-all-chat" onClick={() => onOpenChat(chat.id)}>
                  <I.IconChat width={16} height={16} />
                  <span dir="auto">{chat.title}</span>
                </button>
              ))}
            </div>
          )}
        </div>
      )}
    </div>
  );
  return (
    <>
      {open && <div className="drawer-backdrop" data-testid="drawer-backdrop" onClick={onClose} />}
      <aside ref={asideRef} className={`sidebar ${open ? "drawer-open" : ""}`}
        aria-label={t("navAria")}
        onKeyDown={onNavKeyDown}
        // The same element is the always-visible desktop sidebar: it is a modal dialog only while the mobile drawer is open.
        role={open ? "dialog" : undefined}
        aria-modal={open ? true : undefined}
      >
        <div className="drawer-head mobile-only">
          <strong className="brand">{t("appShortTitle")}</strong>
          <button type="button" className="icon-btn" aria-label={t("closeMenu")} onClick={onClose}>
            <I.IconClose width={18} height={18} />
          </button>
        </div>
        {NAV_GROUPS.map((group) => (
          <div key={group.labelKey} className="nav-group">
            <div className="nav-group-label">{t(group.labelKey)}</div>
            {group.items.map((item) => (item.id === "history" && onOpenChat && onNewChat ? renderHistory(item, onOpenChat, onNewChat) : renderItem(item)))}
          </div>
        ))}
        <div className="nav-pinned">{PINNED_NAV.map(renderItem)}</div>
      </aside>
    </>
  );
}

export function BottomTabBar({
  screen,
  onSelect,
  onOpenDrawer,
}: {
  screen: ScreenId;
  onSelect: (id: ScreenId) => void;
  onOpenDrawer: () => void;
}) {
  const { t } = useI18n();
  const tabs: { id: ScreenId; labelKey: TranslationKey; icon: React.ReactNode }[] = [
    { id: "dashboard", labelKey: "tabHome", icon: <I.IconDashboard width={20} height={20} /> },
    { id: "tasks", labelKey: "navTasks", icon: <I.IconTask width={20} height={20} /> },
    { id: "conversations", labelKey: "navConversations", icon: <I.IconChat width={20} height={20} /> },
  ];
  return (
    <nav className="bottom-tabs" aria-label={t("tabsAria")}>
      {tabs.map((tab) => (
        <button key={tab.id} type="button" className={`tab ${screen === tab.id || (tab.id === "conversations" && screen === "history") ? "active" : ""}`} aria-current={screen === tab.id || (tab.id === "conversations" && screen === "history") ? "page" : undefined} onClick={() => onSelect(tab.id)}>
          {tab.icon}
          <span>{t(tab.labelKey)}</span>
        </button>
      ))}
      <button type="button" className="tab" onClick={onOpenDrawer}>
        <I.IconMenu width={20} height={20} />
        <span>{t("tabMenu")}</span>
      </button>
    </nav>
  );
}

export function PageHeader({
  title,
  subtitle,
  extraActions,
}: {
  title: string;
  subtitle?: string;
  extraActions?: React.ReactNode;
}) {
  return (
    <div className="page-header">
      <div className="page-header-text">
        <h1 className="page-title">{title}</h1>
        {subtitle && <p className="page-subtitle">{subtitle}</p>}
      </div>
      {extraActions && <div className="page-header-actions">{extraActions}</div>}
    </div>
  );
}
