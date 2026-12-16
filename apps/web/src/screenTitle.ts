import type { ScreenId } from "./components/chrome";
import type { TranslationKey } from "./i18n/translations";

export const SCREEN_TITLE_KEY: Record<ScreenId, TranslationKey> = {
  dashboard: "navDashboard",
  mySpace: "navMySpace",
  projects: "navProjects",
  conversations: "navConversations",
  history: "navChatHistory",
  tasks: "navTasks",
  agents: "navAgents",
  memory: "navMemory",
  knowledge: "navKnowledge",
  toolsApprovals: "navToolsApprovals",
  budgets: "navBudgets",
  soc: "navSoc",
  audit: "navAudit",
  notifications: "navNotifications",
  admin: "navAdmin",
  account: "navAccount",
  preferences: "navPreferences",
  guide: "navGuide",
  support: "navSupport",
};

export function screenTitleKeyFor(id: ScreenId): TranslationKey {
  return SCREEN_TITLE_KEY[id];
}

/** Tab/PWA title: the app name before sign-in, then the current screen. */
export function documentTitleFor(authenticated: boolean, screen: ScreenId, t: (key: TranslationKey) => string): string {
  if (!authenticated) return t("appShortTitle");
  return `${t(screenTitleKeyFor(screen))} · ${t("appShortTitle")}`;
}
