import { WakingHint } from "../components/WakingHint";
import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { wrapBidi } from "../components/bidi";
import { isEscapeDismiss, isPlainEnterSubmit } from "../components/keys";
import { findMarks } from "./searchMarks";
import { SEARCH_DEBOUNCE_MS, filterMessages, sortPinnedFirst } from "./conversationsMemo";
import { apiFetch, apiFetchBlob, ApiClientError, ApiList, friendlyError } from "../api/client";
import { guardedSubmit, parseBoundedAmount } from "../components/guard";
import { FailedSendActions } from "./FailedSendActions";
import { LocalDraftReviewAction, localDraftReviewCard } from "./LocalDraftReviewAction";
import { OfflineQueue } from "../components/OfflineQueue";
import { useOnline } from "../pwa/useOnline";
import { scrollTopAfterPrepend, scrolledUpMoreThanScreen, type ScrollSnapshot } from "./chatScroll";
import { Badge, Button, ConfirmDialog, EmptyState, SkeletonList, StateBanner } from "../components/ui";
import { IconCaret, IconChat, IconClose, IconPin } from "../components/icons";
import { useI18n } from "../i18n/I18nContext";
import { VoiceRecorderButton } from "../voice/VoiceRecorderButton";
import { TtsPlayButton } from "../voice/TtsPlayButton";
import { FEATURE_SOON } from "../featureAvailability";
import { localizeDigits, relativeTime } from "./CoreScreens";
import type { TranslationKey } from "../i18n/translations";
import { captureDraftSession, orderDraftRecoveries, sameDraft, type DraftRecovery, type DraftSnapshot } from "../drafts";
import { AttachButton } from "../attachments/AttachButton";
import { AttachmentChips } from "../attachments/AttachmentChips";
import { IconSearch } from "../components/icons";
import { MessageAttachments } from "../attachments/MessageAttachments";
import { scrollBehavior } from "../motion";
import { FromChatDraft, setPendingDraft } from "../foundry/pendingDraft";
import {
  buildMessageAttachments,
  classifyFile,
  precheckFile,
  resolveDocMime,
  MAX_IMAGE_BYTES,
  MAX_IMAGES_PER_MESSAGE,
  nextLocalId,
  uploadChatImage,
  uploadDocumentAttachment,
  type PendingAttachment,
} from "../attachments/attachmentsApi";

type Row = Record<string, unknown>;
type SearchHit = {
  conversation_id: string;
  title: string;
  snippet: string;
  marks: number[][];
  message_id: string | null;
  title_match: boolean;
};

// Auto-link bare http(s) URLs in bubble text; trailing punctuation stays outside the link.
const URL_RE = /https?:\/\/[^\s<>()«»"']+/g;
const URL_TRAIL = /[.,;:!?…،؛؟)\]]+$/;

function Linkified({ text }: { text: string }) {
  const matches = [...text.matchAll(URL_RE)];
  if (!matches.length) return <>{wrapBidi(text)}</>;
  const out: React.ReactNode[] = [];
  let cursor = 0;
  matches.forEach((m, i) => {
    let url = m[0];
    const trail = URL_TRAIL.exec(url);
    if (trail) url = url.slice(0, url.length - trail[0].length);
    if (!url) return;
    const start = m.index ?? 0;
    if (start > cursor) out.push(...wrapBidi(text.slice(cursor, start), `p${i}-`));
    out.push(<a key={i} className="msg-link" dir="ltr" href={url} target="_blank" rel="noopener noreferrer">{url}</a>);
    cursor = start + url.length;
  });
  if (cursor < text.length) out.push(...wrapBidi(text.slice(cursor), "tail"));
  return <>{out}</>;
}

function Highlighted({ text, marks }: { text: string; marks: number[][] }) {
  if (!marks.length) return <>{text}</>;
  const parts: React.ReactNode[] = [];
  let cursor = 0;
  marks.forEach(([s, e], i) => {
    if (s > cursor) parts.push(text.slice(cursor, s));
    parts.push(<mark key={i} className="conv-mark">{text.slice(s, e)}</mark>);
    cursor = e;
  });
  if (cursor < text.length) parts.push(text.slice(cursor));
  return <>{parts}</>;
}

const MemoAttachments = React.memo(MessageAttachments);

function MessageSources({ sources }: { sources: Row[] }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  return (
    <div className="msg-sources-wrap">
      <button type="button" className="msg-sources-toggle" aria-expanded={open} onClick={() => setOpen((v) => !v)}>
        <span dir={bubbleTimeDir(lang)}>{t("sourcesLabel")} · {localizeDigits(sources.length, lang)}</span>
      </button>
      {open && (
        <div className="msg-sources">
          {sources.map((s, i) => (
            <Badge key={i}>{s.kind === "document" ? t("sourceDoc") : t("sourceMemory")}: {String(s.label)}</Badge>
          ))}
        </div>
      )}
    </div>
  );
}

async function copyToClipboard(text: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(text);
    return true;
  } catch {
    // Fallback for webviews/older browsers without the async clipboard API.
    try {
      const ta = document.createElement("textarea");
      ta.value = text;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      const ok = document.execCommand("copy");
      ta.remove();
      return ok;
    } catch {
      return false;
    }
  }
}

// Per-bubble actions: copy text (all messages); retry/dismiss (failed sends).
// Opened by the corner button, a long-press on the bubble, or right-click.
export const MessageActions = React.memo(function MessageActions({
  msgId,
  text,
  failed,
  open,
  onOpenChange,
  onRetry,
  onDismiss,
}: {
  msgId: string;
  text: string;
  failed?: boolean;
  open: boolean;
  onOpenChange: (id: string, open: boolean) => void;
  onRetry?: () => void;
  onDismiss?: () => void;
}) {
  const { t } = useI18n();
  const [copied, setCopied] = useState<"ok" | "fail" | null>(null);
  const copyTimerRef = useRef<number | null>(null);
  useEffect(() => () => { if (copyTimerRef.current !== null) window.clearTimeout(copyTimerRef.current); }, []);
  const wrapRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return undefined;
    const onDown = (event: MouseEvent | TouchEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) onOpenChange(msgId, false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault(); // handled: the screen-level back-out skips this event
        onOpenChange(msgId, false);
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

  return (
    <div className="msg-actions-wrap" ref={wrapRef}>
      <button
        type="button"
        className="msg-actions-btn"
        aria-label={t("messageActions")}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => onOpenChange(msgId, !open)}
      >
        ⋯
      </button>
      {open && (
        <div className="msg-actions-menu" role="menu">
          <button
            type="button"
            role="menuitem"
            onClick={async () => {
              const ok = await copyToClipboard(text);
              setCopied(ok ? "ok" : "fail");
              // Keep the menu open long enough to read the result, then close it.
              copyTimerRef.current = window.setTimeout(() => { setCopied(null); onOpenChange(msgId, false); }, ok ? 1200 : 1800);
            }}
          >
            {copied === "ok" ? t("copiedMsg") : copied === "fail" ? t("copyFailedMsg") : t("copyMessage")}
          </button>
          <span className="sr-only" role="status" aria-live="polite">{copied === "ok" ? t("copiedMsg") : copied === "fail" ? t("copyFailedMsg") : ""}</span>
          {failed && onRetry && (
            <button type="button" role="menuitem" onClick={() => { onOpenChange(msgId, false); onRetry(); }}>
              {t("retrySend")}
            </button>
          )}
          {failed && onDismiss && (
            <button type="button" role="menuitem" className="danger" onClick={() => { onOpenChange(msgId, false); onDismiss(); }}>
              {t("dismissFailed")}
            </button>
          )}
        </div>
      )}
    </div>
  );
});

// Phone-only overflow for the chat header's secondary actions (rename, copy, download, export,
// make-skill). The desktop header keeps its inline buttons; CSS shows one set or the other.
type ConvMenuItem = { key: string; label: string; onSelect?: () => void; children?: ConvMenuItem[] };

function ConvOverflowMenu({ items }: { items: ConvMenuItem[] }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [sub, setSub] = useState<ConvMenuItem | null>(null);
  const wrapRef = useRef<HTMLDivElement | null>(null);
  const triggerRef = useRef<HTMLButtonElement | null>(null);
  const close = () => { setOpen(false); setSub(null); };

  useEffect(() => {
    if (!open) return undefined;
    const first = wrapRef.current?.querySelector<HTMLElement>('[role="menuitem"]');
    first?.focus();
    const onDown = (event: MouseEvent | TouchEvent) => {
      if (wrapRef.current && !wrapRef.current.contains(event.target as Node)) close();
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") {
        event.preventDefault(); // handled here: the screen-level back-out skips this event
        close();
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

  if (items.length === 0) return null;
  return (
    <div className="conv-more-wrap" ref={wrapRef}>
      <button
        type="button"
        ref={triggerRef}
        className="icon-btn conv-more-btn"
        aria-label={t("convMoreActions")}
        title={t("convMoreActions")}
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((v) => !v)}
      >
        ⋯
      </button>
      {open && (
        <div className="conv-more-menu" role="menu">
          {sub ? (
            <>
              <button type="button" role="menuitem" className="conv-more-back" onClick={() => setSub(null)}>
                {t("back")}
              </button>
              {(sub.children ?? []).map((it) => (
                <button key={it.key} type="button" role="menuitem" onClick={() => { close(); it.onSelect?.(); }}>
                  {it.label}
                </button>
              ))}
            </>
          ) : (
            items.map((it) => (
              <button key={it.key} type="button" role="menuitem" aria-haspopup={it.children ? "menu" : undefined} onClick={() => { if (it.children) setSub(it); else { close(); it.onSelect?.(); } }}>
                {it.label}
              </button>
            ))
          )}
        </div>
      )}
    </div>
  );
}

// Day-divider label for the message thread: اليوم / أمس / full date (with year when it differs).
export function dayLabel(iso: unknown, nowMs: number, t: (key: TranslationKey) => string, lang: string): string {
  const d = new Date(String(iso || ""));
  if (!Number.isFinite(d.getTime())) return "";
  const now = new Date(nowMs);
  const sameDay = (a: Date, b: Date) => a.getFullYear() === b.getFullYear() && a.getMonth() === b.getMonth() && a.getDate() === b.getDate();
  if (sameDay(d, now)) return t("dayToday");
  const yesterday = new Date(nowMs - 86400000);
  if (sameDay(d, yesterday)) return t("dayYesterday");
  const opts: Intl.DateTimeFormatOptions = { weekday: "long", day: "numeric", month: "long" };
  if (d.getFullYear() !== now.getFullYear()) opts.year = "numeric";
  return d.toLocaleDateString(lang === "ar" ? "ar-u-nu-latn" : "en", opts);
}

// Short clock time shown under each bubble (24h; Eastern digits in Arabic, deterministic).
/** PG returns booleans, SQLite returns 0/1: both mean pinned when truthy. */
export function isPinned(c: unknown): boolean {
  const v = (c as { pinned?: unknown } | null)?.pinned;
  return v === true || v === 1 || v === "1";
}

export function bubbleTime(iso: unknown, lang: string): string {
  const d = new Date(String(iso || ""));
  if (!Number.isFinite(d.getTime())) return "";
  const raw = `${String(d.getHours()).padStart(2, "0")}:${String(d.getMinutes()).padStart(2, "0")}`;
  return raw;
}

// Timestamp direction: Arabic runs RTL but the HH:MM clock is LTR, so keep the
// bubble timestamp on a stable LTR baseline (matches the day-pill behavior).
export function bubbleTimeDir(lang: string): "ltr" | undefined {
  return lang === "ar" ? "ltr" : undefined;
}

// Full date + time shown when a bubble's timestamp is tapped.
export function bubbleFullTime(iso: unknown, lang: string): string {
  const d = new Date(String(iso || ""));
  if (!Number.isFinite(d.getTime())) return "";
  const date = d.toLocaleDateString(lang === "ar" ? "ar-u-nu-latn" : "en", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const time = bubbleTime(iso, lang);
  const raw = `${date}${lang === "ar" ? "، " : ", "}${time}`;
  // Keep Arabic digits deterministic across environments (Node ICU varies).
  return raw;
}

// Local calendar-day key used to decide where dividers go.
function dayKey(iso: unknown): string {
  const d = new Date(String(iso || ""));
  if (!Number.isFinite(d.getTime())) return "";
  return `${d.getFullYear()}-${d.getMonth()}-${d.getDate()}`;
}

export function ConversationsScreen({
  projectId,
  conversations,
  onReload,
  startView = "chat",
  resetKey = 0,
  onViewChange,
  openRequest,
  onActiveChat,
  onNewChatRequest,
  onMakeSkill,
  loading = false,
}: {
  projectId: string;
  conversations: Row[];
  onReload: () => Promise<void>;
  startView?: "chat" | "list";
  resetKey?: number;
  onViewChange?: (view: "chat" | "list") => void;
  openRequest?: { id: string; key: number } | null;
  onActiveChat?: (id: string) => void;
  onNewChatRequest?: () => void;
  onMakeSkill?: () => void;
  loading?: boolean;
}) {
  const { t, lang } = useI18n();
  const [view, setCurrentView] = useState<"chat" | "list">(startView);
  const viewRef = useRef(view);
  const editorEpoch = useRef(0);
  const editorRevision = useRef(0);
  const projectRef = useRef(projectId);
  projectRef.current = projectId;
  const mounted = useRef(true);
  React.useLayoutEffect(() => {
    mounted.current = true;
    return () => { mounted.current = false; editorEpoch.current += 1; };
  }, []);
  function setView(next: "chat" | "list") {
    if (viewRef.current !== next) editorEpoch.current += 1;
    viewRef.current = next;
    setCurrentView(next);
  }
  useEffect(() => {
    onViewChange?.(view);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [view]);
  const [selectedId, setSelectedId] = useState("");
  useEffect(() => {
    onActiveChat?.(selectedId);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [selectedId]);
  const [messages, setMessages] = useState<Row[]>([]);
  const [messagesError, setMessagesError] = useState(false);
  const [draftSession] = useState(captureDraftSession);
  const [firstDraft] = useState(() => draftSession.snapshot("new"));
  const [content, setContent] = useState(() => firstDraft?.text ?? "");
  const contentRef = useRef(content);
  const draftSnapshotRef = useRef<DraftSnapshot | null>(firstDraft);
  const draftConvRef = useRef<string>("new");
  function updateComposer(next: string | ((previous: string) => string), edited = true) {
    if (!mounted.current || !draftSession.isCurrent()) return;
    const text = typeof next === "function" ? next(contentRef.current) : next;
    if (contentRef.current === text) return;
    editorRevision.current += 1;
    contentRef.current = text;
    // Preserve the last valid edit before a different tab can invalidate this
    // generation. A delayed cleanup must not resurrect or overwrite it.
    if (edited) draftSnapshotRef.current = draftSession.write(draftConvRef.current, text);
    setContent(text);
  }
  const [sending, setSending] = useState(false);
  const sendingOrigin = useRef<{ project: string; id: string } | null>(null);
  const sendingHere = sending && sendingOrigin.current?.project === projectId &&
    sendingOrigin.current?.id === (selectedId || "new");
  const [pendingAtts, setPendingAttachmentState] = useState<PendingAttachment[]>([]);
  const pendingAttsRef = useRef<PendingAttachment[]>([]);
  function setPendingAtts(change: (current: PendingAttachment[]) => PendingAttachment[]) {
    const next = change(pendingAttsRef.current);
    pendingAttsRef.current = next;
    setPendingAttachmentState(next);
  }
  const [dropActive, setDropActive] = useState(false);
  const dragDepthRef = useRef(0);
  const [voiceAutoplayId, setVoiceAutoplayId] = useState<string | null>(null);
  const voiceDraftRef = useRef(false);
  const [error, setError] = useState<string | null>(null);
  const [skillBusy, setSkillBusy] = useState(false);
  async function makeSkill() {
    if (!selectedId || skillBusy) return;
    setSkillBusy(true);
    setError(null);
    try {
      const d = await apiFetch<FromChatDraft>("/skills/from-conversation", { method: "POST", body: JSON.stringify({ conversation_id: selectedId }) });
      setPendingDraft(d);
      onMakeSkill?.();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setSkillBusy(false);
    }
  }
  const [confirmDeleteId, setConfirmDeleteId] = useState<string | null>(null);
  const [menuId, setMenuId] = useState<string | null>(null);
  const rowPressRef = useRef<number | null>(null);
  const [renameTarget, setRenameTarget] = useState<{ id: string; value: string } | null>(null);
  const [query, setQuery] = useState("");
  const searchInputRef = useRef<HTMLInputElement | null>(null);
  const [hits, setHits] = useState<SearchHit[] | null>(null);
  const [activeHit, setActiveHit] = useState(0);
  const [searchMode, setSearchMode] = useState("text");
  const [searching, setSearching] = useState(false);
  const [highlightId, setHighlightId] = useState<string | null>(null);
  // Reduced motion swaps the flash animation for a static ring; clear it after
  // a few seconds so the bubble does not stay highlighted forever.
  const highlightTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);
  useEffect(() => {
    if (!highlightId) return;
    if (typeof window === "undefined" || !window.matchMedia || !window.matchMedia("(prefers-reduced-motion: reduce)").matches) return;
    highlightTimerRef.current = setTimeout(() => setHighlightId(null), 4000);
    return () => { if (highlightTimerRef.current) clearTimeout(highlightTimerRef.current); };
  }, [highlightId]);
  const [unreadDividerId, setUnreadDividerId] = useState<string | null>(null);
  const unreadJumpDoneRef = useRef(false);
  const [msgMenuFor, setMsgMenuFor] = useState<string | null>(null);
  // Stable handler so memoized bubble actions do not re-render on every parent render.
  const setMsgOpen = useCallback((id: string, open: boolean) => setMsgMenuFor((cur) => (open ? id : cur === id ? null : cur)), []);
  const [transcriptCopied, setTranscriptCopied] = useState(false);
  const [expandedMsgs, setExpandedMsgs] = useState<Set<string>>(new Set());
  const [fullTimeMsgs, setFullTimeMsgs] = useState<Set<string>>(new Set());
  type FailedSend = { text: string; attachments: Record<string, unknown>[] };
  const [failedSends, setFailedSends] = useState<Record<string, FailedSend>>({});
  const [storedRecoveries, setStoredRecoveries] = useState<Record<string, DraftRecovery[]>>({});
  const [localRecoveries, setLocalRecoveries] = useState<Record<string, DraftRecovery[]>>({});
  const [selectedRecoveries, setSelectedRecoveries] = useState<Record<string, string>>({});
  const [dismissedRecoveries, setDismissedRecoveries] = useState<Record<string, string[]>>({});
  const [recoveryError, setRecoveryError] = useState<{ id: string; message: string } | null>(null);
  type CopyReview = { project: string; id: string; source: string | null; destination: string | null; savedAttempt: string | null; scanComplete: boolean };
  const [recoveryReadView, setRecoveryReadView] = useState<{ incomplete: Record<string, boolean>; preview: CopyReview | null }>({ incomplete: {}, preview: null });
  const copyReviewSelection = useRef<{ project: string; recovery: DraftRecovery } | null>(null);
  const draftRecovery = recoveryReadView.preview;
  const allRecoveryOptions = [...new Map([
    ...(storedRecoveries[projectId] || []), ...(localRecoveries[projectId] || []),
  ].map((recovery) => [recovery.id, recovery])).values()].sort(orderDraftRecoveries);
  const hiddenRecoveryIds = dismissedRecoveries[projectId] || [];
  const recoveryOptions = allRecoveryOptions.filter((recovery) => !hiddenRecoveryIds.includes(recovery.id));
  const hasDismissedRecovery = recoveryOptions.length < allRecoveryOptions.length;
  const emptyCreated = recoveryOptions.find((recovery) => recovery.id === selectedRecoveries[projectId]) ?? recoveryOptions[0];
  const attemptPosition = (id: string) => allRecoveryOptions.findIndex((recovery) => recovery.id === id) + 1;

  function refreshRecoveries(project: string) {
    if (!project || !draftSession.isCurrent()) return;
    const scan = draftSession.readRecoveries(project);
    const { records, complete } = scan;
    const selection = copyReviewSelection.current;
    const preview = selection?.project === project ? readSavedDraftCopies(project, selection.recovery, scan) : undefined;
    // Publish the scan warning and its open preview together. A complete
    // background read cannot clear the warning while leaving old preview text.
    setRecoveryReadView((old) => {
      const incomplete = Boolean(old.incomplete[project]) === !complete ? old.incomplete : { ...old.incomplete, [project]: !complete };
      return incomplete === old.incomplete && !preview ? old : { incomplete, preview: preview ?? old.preview };
    });
    setStoredRecoveries((old) => {
      const previous = old[project] || [];
      if (!records.length && (!complete || !previous.length)) return old;
      if (complete) return { ...old, [project]: records };
      // A partial read can reveal a new attempt, but cannot establish that an
      // earlier verified record is gone. Keep both until a complete scan.
      const known = new Map([...previous, ...records].map((recovery) => [recovery.id, recovery]));
      return { ...old, [project]: [...known.values()] };
    });
  }
  useEffect(() => {
    if (!projectId) return;
    refreshRecoveries(projectId);
    const update = (event: StorageEvent) => {
      if (event.storageArea === localStorage && draftSession.isRecoveryChange(projectId, event.key)) refreshRecoveries(projectId);
    };
    window.addEventListener("storage", update);
    return () => window.removeEventListener("storage", update);
    // The draft session is fixed for this mounted editor.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [draftSession, projectId]);
  function removeLocalRecovery(project: string, id: string) {
    setLocalRecoveries((old) => ({ ...old, [project]: (old[project] || []).filter((recovery) => recovery.id !== id) }));
  }
  function dismissEmptyCreated(project: string, id: string) {
    // Dismiss the current UI notice only; the unresolved record and both draft
    // slots stay untouched. A reload or the explicit review button can show it.
    setDismissedRecoveries((old) => ({ ...old, [project]: [...(old[project] || []), id] }));
    openSeqRef.current += 1;
    closeDraftCopyReview();
    setRecoveryError((old) => old?.id === id ? null : old);
    refreshRecoveries(project);
  }
  function showEmptyCreated(project: string, id: string, reason: DraftRecovery["reason"], attempted: DraftSnapshot) {
    if (!mounted.current || !draftSession.isCurrent() || !/^[A-Za-z0-9-]+$/.test(id) || id === "new") return;
    const recovery = { id, reason, attempted };
    // A live tab can still report a failure it directly observed, even if a
    // write failed. A later mount uses only persisted evidence and may know less.
    const persisted = draftSession.recordRecovery(project, recovery);
    if (persisted) {
      removeLocalRecovery(project, id);
      setStoredRecoveries((old) => ({ ...old, [project]: [...(old[project] || []).filter((r) => r.id !== id), recovery] }));
    } else {
      setLocalRecoveries((old) => ({ ...old, [project]: [...(old[project] || []).filter((r) => r.id !== id), recovery] }));
    }
    if (projectRef.current === project) closeDraftCopyReview();
    setSelectedRecoveries((old) => ({ ...old, [project]: id }));
    setDismissedRecoveries((old) => ({ ...old, [project]: (old[project] || []).filter((entry) => entry !== id) }));
    refreshRecoveries(project);
    void onReload().catch(() => {});
  }
  const failedKey = (project: string, id: string) => JSON.stringify([project, id]);
  const failedSend = failedSends[failedKey(projectId, selectedId || "new")] ?? null;
  function rememberFailure(project: string, id: string, next: FailedSend | null) {
    if (!mounted.current || !draftSession.isCurrent()) return;
    const key = failedKey(project, id);
    setFailedSends((prev) => {
      const updated = { ...prev };
      if (next) updated[key] = next;
      else delete updated[key];
      return updated;
    });
  }
  const captureEditor = () => ({
    project: projectRef.current, id: draftConvRef.current, generation: editorEpoch.current, revision: editorRevision.current,
    draft: draftSnapshotRef.current, temporaryDraft: null as DraftSnapshot | null,
  });
  function ownsEditor(origin: ReturnType<typeof captureEditor>, exactText = false) {
    return mounted.current && draftSession.isCurrent() && viewRef.current === "chat" &&
      projectRef.current === origin.project && draftConvRef.current === origin.id && editorEpoch.current === origin.generation &&
      (!exactText || editorRevision.current === origin.revision);
  }
  const online = useOnline();
  const [draftsVersion, setDraftsVersion] = useState(0);
  const [chatSearchOpen, setChatSearchOpen] = useState(false);
  const [chatQuery, setChatQuery] = useState("");
  const longPressRef = useRef<number | null>(null);
  const [showScrollBottom, setShowScrollBottom] = useState(false);
  const [newBelow, setNewBelow] = useState(false);
  // Set by handleSend so the next messages render always lands on the owner's own
  // message + reply, even if he had scrolled up to read history.
  const forceScrollRef = useRef(false);
  const scrollSnapRef = useRef<ScrollSnapshot | null>(null);
  const messagesRef = useRef<HTMLDivElement | null>(null);
  // True while the reader sits at the bottom of the thread (kept by the scroll handler).
  const pinnedBottomRef = useRef(true);
  const composerRef = useRef<HTMLTextAreaElement | null>(null);
  const focusTriesRef = useRef(0);
  const listRef = useRef<HTMLDivElement | null>(null);
  const listScrollRef = useRef<{ el: HTMLElement | null; top: number } | null>(null);

  const startDraft = useCallback(() => {
    editorEpoch.current += 1;
    swapDraft("");
    setSelectedId("");
    setMessages([]);
    setError(null);
    setRenameTarget(null);
    setHighlightId(null);
    setTimeout(focusComposer, 0);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Entering via the conversations tab (or sidebar) = fresh empty chat; via history = the list.
  useEffect(() => {
    startDraft();
    setView(startView);
    setQuery("");
    setHits(null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetKey, startView, projectId]);

  useEffect(() => {
    if (menuId === null) return undefined;
    const onDown = (event: MouseEvent | TouchEvent) => {
      if (listRef.current && !(event.target as HTMLElement).closest(".conv-menu, .conv-menu-btn")) setMenuId(null);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === "Escape") setMenuId(null);
    };
    document.addEventListener("mousedown", onDown);
    document.addEventListener("touchstart", onDown);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("mousedown", onDown);
      document.removeEventListener("touchstart", onDown);
      document.removeEventListener("keydown", onKey);
    };
  }, [menuId]);

  // Debounced search (explicit typing pause; the server only spends a model call when plain matches are scarce).
  useEffect(() => {
    const q = query.trim();
    if (!q) {
      setHits(null);
      setSearching(false);
      return undefined;
    }
    setSearching(true);
    let alive = true;
    const id = window.setTimeout(async () => {
      try {
        const res = await apiFetch<{ items: SearchHit[]; mode: string }>(
          `/conversations/search?q=${encodeURIComponent(q)}${projectId ? `&project_id=${encodeURIComponent(projectId)}` : ""}`,
        );
        if (alive) {
          setHits(res.items);
          setSearchMode(res.mode);
          setActiveHit(0);
        }
      } catch (err) {
        if (alive) {
          setHits([]);
          setError(friendlyError(err));
        }
      } finally {
        if (alive) setSearching(false);
      }
    }, SEARCH_DEBOUNCE_MS);
    return () => {
      alive = false;
      window.clearTimeout(id);
    };
  }, [query, projectId]);

  async function loadMessages(id: string): Promise<Row[]> {
    // Newest messages first (tail), then older pages, so long chats never miss the latest.
    let all: Row[] = [];
    let before: string | null = null;
    for (let page = 0; page < 5; page += 1) {
      const res: ApiList & { prev_cursor?: string | null } = await apiFetch<ApiList & { prev_cursor?: string | null }>(
        `/conversations/${id}/messages?limit=100&tail=true${before ? `&before=${before}` : ""}`,
      );
      all = [...res.items, ...all];
      if (!res.prev_cursor) break;
      before = res.prev_cursor;
    }
    return all;
  }

  // Synchronous swap so the previous conversation's draft never renders a single
  // frame inside the newly opened one. Call before every setSelectedId.
  function swapDraft(nextId: string, verified?: DraftSnapshot) {
    const prev = draftConvRef.current;
    const next = nextId || "new";
    if (prev === next) return;
    saveDraft();
    editorEpoch.current += 1;
    voiceDraftRef.current = false;
    setPendingAtts((prev) => {
      prev.forEach((p) => { if (p.previewUrl) URL.revokeObjectURL(p.previewUrl); });
      return [];
    });
    draftConvRef.current = next;
    const nextDraft = verified ?? draftSession.snapshot(next);
    draftSnapshotRef.current = nextDraft;
    updateComposer(nextDraft?.text ?? "", false);
  }

  function saveDraft() {
    setDraftsVersion((v) => v + 1);
  }

  function finishSubmittedDraft(origin: ReturnType<typeof captureEditor>, sent: boolean) {
    if (origin.draft && draftSession.removeIfUnchanged(origin.id, origin.draft) && sent) {
      draftSession.pruneAcknowledgedCopy(origin.id, origin.draft);
      if (origin.temporaryDraft) draftSession.pruneAcknowledgedCopy("new", origin.temporaryDraft);
    }
    const latest = draftSession.snapshot(origin.id);
    draftSnapshotRef.current = latest;
    if (!latest || (sameDraft(latest, origin.draft) && latest.text)) {
      setError(t("checkUnsentDraftCopies"));
      return;
    }
    if (sent && origin.temporaryDraft) {
      if (draftSession.forgetRecovery(origin.project, origin.id)) removeLocalRecovery(origin.project, origin.id);
      refreshRecoveries(origin.project);
    }
    updateComposer(latest.text, false);
    if (latest.text) setError(t("checkLatestDraftBeforeSending"));
    setDraftsVersion((v) => v + 1);
  }

  // Focus the composer when it won't pop the mobile keyboard (fine pointers only).
  function focusComposer() {
    try {
      if (!window.matchMedia("(pointer: fine)").matches) return;
      // Emulators and hybrid devices can report a fine pointer while being touch-first: a focus()
      // there opens the soft keyboard and shrinks the viewport on entry.
      if (typeof navigator !== "undefined" && navigator.maxTouchPoints > 0) return;
      const el = composerRef.current;
      // The composer can mount a moment after this runs (slow first render): retry briefly instead of giving up.
      if (!el) { if (focusTriesRef.current < 40) { focusTriesRef.current += 1; setTimeout(focusComposer, 50); } else { focusTriesRef.current = 0; } return; }
      focusTriesRef.current = 0;
      // Never steal focus from a menu or dialog the user just opened (the account menu, the
      // notification panel, ...): the late projects/data load re-runs this, and moving focus
      // closed the open menu. A nav button or <body> focus is still replaced by the composer.
      const active = document.activeElement;
      if (active && active.closest('[role="menu"], [role="dialog"], [role="listbox"], [aria-modal="true"]')) return;
      el?.focus();
    } catch { /* matchMedia unavailable */ }
  }

  // Remember where the conversation list was scrolled to so coming back from a
  // chat lands in the same place. The scroller is the nearest scrollable
  // ancestor of the list, or the window.
  function saveListScroll() {
    let el: HTMLElement | null = listRef.current;
    while (el) {
      const st = getComputedStyle(el);
      if ((st.overflowY === "auto" || st.overflowY === "scroll") && el.scrollHeight > el.clientHeight) {
        listScrollRef.current = { el, top: el.scrollTop };
        return;
      }
      el = el.parentElement;
    }
    listScrollRef.current = { el: null, top: window.scrollY };
  }

  useEffect(() => {
    if (view !== "list") return undefined;
    const saved = listScrollRef.current;
    if (!saved || saved.top <= 0) return undefined;
    // The immersive-chat layout may still be applied on the first frame after
    // going back, which clamps the scroll to 0; retry a few frames until it sticks.
    let cancelled = false;
    let attempts = 0;
    const apply = () => {
      if (cancelled) return;
      if (saved.el && document.contains(saved.el)) saved.el.scrollTop = saved.top;
      else if (!saved.el) window.scrollTo(0, saved.top);
      const now = saved.el ? saved.el.scrollTop : window.scrollY;
      attempts += 1;
      if (Math.abs(now - saved.top) > 4 && attempts < 8) requestAnimationFrame(apply);
    };
    const frame = requestAnimationFrame(apply);
    return () => { cancelled = true; cancelAnimationFrame(frame); };
  }, [view]);

  // Long-press (touch) or right-click (desktop) opens a list row's ⋯ menu.
  function rowLongPressProps(id: string) {
    return {
      onTouchStart: () => {
        rowPressRef.current = window.setTimeout(() => setMenuId(id), 500);
      },
      onTouchEnd: () => {
        if (rowPressRef.current) { window.clearTimeout(rowPressRef.current); rowPressRef.current = null; }
      },
      onTouchMove: () => {
        if (rowPressRef.current) { window.clearTimeout(rowPressRef.current); rowPressRef.current = null; }
      },
      onContextMenu: (e: React.MouseEvent) => {
        e.preventDefault();
        setMenuId(id);
      },
    };
  }

  // Read marker: tell the API this chat was seen; refresh the list only when a badge needs clearing.
  async function markRead(id: string, refresh: boolean) {
    try {
      await apiFetch(`/conversations/${id}/read`, { method: "POST" });
      if (refresh) await onReload();
    } catch {
      // best effort; the badge simply stays until the next successful open
    }
  }

  // Bumped on every open/retry so a slow response for a conversation the user
  // already left cannot overwrite the one now on screen.
  const openSeqRef = useRef(0);

  async function openConversation(id: string, targetMessageId: string | null = null) {
    if (!mounted.current || !draftSession.isCurrent()) return;
    const seq = ++openSeqRef.current;
    setError(null);
    // Opening a conversation always lands on the latest message (unless a
    // search match targets a specific one); only later arrivals keep place.
    if (!targetMessageId) forceScrollRef.current = true;
    saveListScroll();
    swapDraft(id);
    setSelectedId(id);
    setRenameTarget(null);
    setHighlightId(targetMessageId);
    setView("chat");
    const origin = captureEditor();
    try {
      const unread = Number(conversations.find((c) => String(c.id) === id)?.unread_count || 0);
      const loaded = await loadMessages(id);
      if (seq !== openSeqRef.current || !ownsEditor(origin)) return;
      setMessages(loaded);
      // Mark where the unread run starts (only when it begins inside the loaded window).
      setUnreadDividerId(unread > 0 && unread < loaded.length ? String(loaded[loaded.length - unread].id) : null);
      unreadJumpDoneRef.current = false;
      setMessagesError(false);
      focusComposer();
      void markRead(id, unread > 0);
    } catch (err) {
      if (seq !== openSeqRef.current || !ownsEditor(origin)) return;
      if (err instanceof ApiClientError && err.status === 404) {
        // Stale id (deleted, or left over from another account): drop it and go back to the list.
        setSelectedId("");
        setMessages([]);
        setMessagesError(false);
        setView("list");
        return;
      }
      // Never leave the previous conversation's messages under this title.
      setMessages([]);
      setMessagesError(true);
      setError(friendlyError(err));
    }
  }

  // Retry after a failed message load (transient network/API blips).
  async function retryMessages() {
    const origin = captureEditor();
    if (!selectedId || !ownsEditor(origin)) return;
    const seq = ++openSeqRef.current;
    setMessagesError(false);
    setError(null);
    try {
      const loaded = await loadMessages(selectedId);
      if (seq !== openSeqRef.current || !ownsEditor(origin)) return;
      setMessages(loaded);
    } catch (err) {
      if (seq !== openSeqRef.current || !ownsEditor(origin)) return;
      setMessages([]);
      setMessagesError(true);
      setError(friendlyError(err));
    }
  }

  // A specific conversation was chosen elsewhere (sidebar): open exactly that one.
  useEffect(() => {
    if (openRequest) void openConversation(openRequest.id);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [openRequest?.key]);

  // Auto-grow the composer up to 5 lines (122px, B015), then let it scroll internally.
  // Empty content clears the inline height: a wrapped placeholder inflates
  // scrollHeight, which would leave the composer stuck tall after sending.
  useEffect(() => {
    const el = composerRef.current;
    if (!el) return;
    if (!content) {
      el.style.height = "";
      return;
    }
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 122)}px`;
  }, [content]);

  // After messages render: jump to the matched message from search; otherwise
  // scroll to the latest message only when the user is already near the bottom
  // or just sent a message himself. If he scrolled up to read, keep his place
  // and show a "new below" pill instead of yanking the view down.
  useEffect(() => {
    const box = messagesRef.current;
    if (!box || messages.length === 0) return;
    if (highlightId) {
      const el = document.getElementById(`msg-${highlightId}`);
      if (el) {
        // The chat layout can clamp the first frame's scroll (same issue as the
        // list-scroll restore), so retry across frames until the match is centered.
        let frames = 0;
        const jump = () => {
          el.scrollIntoView({ block: "center" });
          const r = el.getBoundingClientRect();
          const b = box.getBoundingClientRect();
          const offCenter = Math.abs((r.top + r.bottom) / 2 - (b.top + b.bottom) / 2);
          frames += 1;
          if (offCenter > 24 && frames < 8) requestAnimationFrame(jump);
        };
        requestAnimationFrame(jump);
        return;
      }
      box.scrollTop = 0; // match is beyond the loaded window: land on the conversation top
      return;
    }
    if (unreadDividerId && !unreadJumpDoneRef.current) {
      const el = box.querySelector(".conv-unread-divider");
      if (el) {
        // Land on the unread divider instead of the latest message, once per open.
        // Same first-frame clamp as the search jump: retry across frames.
        unreadJumpDoneRef.current = true;
        forceScrollRef.current = false;
        let frames = 0;
        const jump = () => {
          (el as HTMLElement).scrollIntoView({ block: "start" });
          const r = (el as HTMLElement).getBoundingClientRect();
          const b = box.getBoundingClientRect();
          frames += 1;
          if (Math.abs(r.top - b.top) > 24 && frames < 8) requestAnimationFrame(jump);
        };
        requestAnimationFrame(jump);
        return;
      }
    }
    // Older messages were prepended: keep the message the reader was looking at in place.
    const keepTop = forceScrollRef.current ? null : scrollTopAfterPrepend(scrollSnapRef.current, messages.map((m) => String(m.id)), box.scrollHeight);
    if (keepTop !== null) {
      box.scrollTop = keepTop;
      scrollSnapRef.current = { firstId: String(messages[0].id), scrollHeight: box.scrollHeight, scrollTop: box.scrollTop };
      return;
    }
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 160;
    if (forceScrollRef.current || nearBottom) {
      box.scrollTop = box.scrollHeight;
      setNewBelow(false);
      // The thread can still change size after this assignment (older Chromium/WebView finishes
      // laying out the header toolbar and bubbles a frame later, and clamps scrollTop), which left
      // it ~80px short of the bottom with the last message cut off. Re-pin for about half a second
      // unless the reader touched or scrolled it meanwhile.
      let userMoved = false;
      const stop = () => { userMoved = true; };
      const evs = ["wheel", "touchstart", "pointerdown", "keydown"] as const;
      evs.forEach((ev) => box.addEventListener(ev, stop, { passive: true }));
      let frames = 0;
      const repin = () => {
        frames += 1;
        if (userMoved || !document.contains(box) || frames > 30) {
          evs.forEach((ev) => box.removeEventListener(ev, stop));
          return;
        }
        if (box.scrollHeight - box.clientHeight - box.scrollTop > 1) box.scrollTop = box.scrollHeight;
        requestAnimationFrame(repin);
      };
      requestAnimationFrame(repin);
    } else {
      setNewBelow(true);
    }
    forceScrollRef.current = false;
    scrollSnapRef.current = { firstId: String(messages[0].id), scrollHeight: box.scrollHeight, scrollTop: box.scrollTop };
  }, [messages, highlightId, unreadDividerId, view]);

  function handleMessagesScroll() {
    const box = messagesRef.current;
    if (!box) return;
    const dist = box.scrollHeight - box.scrollTop - box.clientHeight;
    setShowScrollBottom(scrolledUpMoreThanScreen(box.scrollHeight, box.scrollTop, box.clientHeight));
    scrollSnapRef.current = messages.length ? { firstId: String(messages[0].id), scrollHeight: box.scrollHeight, scrollTop: box.scrollTop } : null;
    pinnedBottomRef.current = dist < 80;
    if (dist < 80) setNewBelow(false);
  }

  // The soft keyboard opening/closing resizes the WebView (innerHeight / visualViewport). The thread
  // shrinks or grows under a fixed scrollTop, which left the last message hidden behind the composer.
  // While the reader is at the bottom, keep the thread pinned through the resize.
  useEffect(() => {
    let raf = 0;
    const onResize = () => {
      if (!pinnedBottomRef.current) return;
      let frames = 0;
      cancelAnimationFrame(raf);
      const pin = () => {
        const box = messagesRef.current;
        if (!box || !pinnedBottomRef.current) return;
        box.scrollTop = box.scrollHeight;
        pinnedBottomRef.current = true;
        frames += 1;
        if (frames < 20) raf = requestAnimationFrame(pin);
      };
      raf = requestAnimationFrame(pin);
    };
    window.addEventListener("resize", onResize);
    const vv = window.visualViewport;
    if (vv) vv.addEventListener("resize", onResize);
    return () => {
      cancelAnimationFrame(raf);
      window.removeEventListener("resize", onResize);
      if (vv) vv.removeEventListener("resize", onResize);
    };
  }, []);

  // Drag-and-drop file attachments onto the chat. The depth counter keeps the
  // overlay steady while dragging across child elements.
  function dragHasFiles(e: React.DragEvent): boolean {
    return Array.from(e.dataTransfer?.types || []).includes("Files");
  }

  function handleDragEnter(e: React.DragEvent) {
    if (!dragHasFiles(e)) return;
    e.preventDefault();
    dragDepthRef.current += 1;
    setDropActive(true);
  }

  function handleDragOver(e: React.DragEvent) {
    if (!dragHasFiles(e)) return;
    e.preventDefault();
    e.dataTransfer.dropEffect = "copy";
  }

  function handleDragLeave(e: React.DragEvent) {
    if (!dragHasFiles(e)) return;
    dragDepthRef.current = Math.max(0, dragDepthRef.current - 1);
    if (dragDepthRef.current === 0) setDropActive(false);
  }

  function handleDrop(e: React.DragEvent) {
    if (!dragHasFiles(e)) return;
    e.preventDefault();
    dragDepthRef.current = 0;
    setDropActive(false);
    const files = Array.from(e.dataTransfer?.files || []);
    if (files.length && projectId && !sending) addAttachmentFiles(files);
  }

  // Keyboard shortcuts: Ctrl/Cmd+K jumps to search; "n" starts a new chat when
  // focus is not in a text field (Gmail-style).
  useEffect(() => {
    function inTextField(el: EventTarget | null): boolean {
      const node = el as HTMLElement | null;
      if (!node || !node.tagName) return false;
      const tag = node.tagName;
      return tag === "INPUT" || tag === "TEXTAREA" || tag === "SELECT" || node.isContentEditable;
    }
    function onSearchShortcut(e: KeyboardEvent) {
      if ((e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "k") {
        // The command palette owns Ctrl/Cmd+K unless focus is already in a chat
        // search box; there the key keeps its original "jump to search" meaning.
        const el = e.target as HTMLElement | null;
        if (!el || typeof el.closest !== "function" || !el.closest("[data-chat-search]")) return;
        e.preventDefault();
        setView("list");
        requestAnimationFrame(() => searchInputRef.current?.focus());
        return;
      }
      if (e.key.toLowerCase() === "n" && !e.ctrlKey && !e.metaKey && !e.altKey && !e.isComposing && !inTextField(e.target)) {
        if (!projectId) return;
        e.preventDefault();
        if (onNewChatRequest) onNewChatRequest();
        else {
          startDraft();
          setView("chat");
        }
        return;
      }
      // Escape outside a text field backs out of the chat to the list. Menus,
      // the lightbox, the search box and rename forms handle their own Escape
      // first (their effects register before this screen-level one) and mark
      // the event defaultPrevented so Escape never does both jobs at once.
      if (e.key === "Escape" && !e.defaultPrevented && !e.isComposing && !inTextField(e.target) && view === "chat") {
        saveDraft();
        setView("list");
      }
    }
    window.addEventListener("keydown", onSearchShortcut);
    return () => window.removeEventListener("keydown", onSearchShortcut);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId, onNewChatRequest, view]);

  // Long bubbles collapse to a few lines with a show more/less toggle.
  const LONG_MSG_CHARS = 600;

  function toggleFullTime(id: string) {
    setFullTimeMsgs((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  function toggleMsgExpanded(id: string) {
    setExpandedMsgs((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  }

  // In-conversation search filters the loaded bubbles client-side.
  const chatQueryTrim = chatQuery.trim();
  const visibleMessages = useMemo(() => filterMessages(messages, chatQueryTrim), [messages, chatQueryTrim]);
  const sortedConversations = useMemo(() => sortPinnedFirst(conversations, isPinned), [conversations]);

  // The whole conversation as plain text: title, then "sender: content" lines.
  function buildTranscriptText(): string {
    const you = t("senderYou");
    const a30 = t("senderA30");
    const lines = messages.flatMap((m) => {
      const out = [`[${bubbleTime(m.created_at, lang)}] ${m.sender_type === "user" ? you : a30}: ${String(m.content)}`];
      const atts = Array.isArray(m.attachments) ? (m.attachments as Record<string, unknown>[]) : [];
      for (const a of atts) {
        const name = String(a.filename || "").trim();
        if (name) out.push(`📎 ${name}`);
      }
      return out;
    });
    return [String(currentTitle || ""), ...lines].filter(Boolean).join("\n\n");
  }

  async function copyTranscript() {
    const text = buildTranscriptText();
    if (!text.trim()) return;
    const ok = await copyToClipboard(text);
    if (ok) {
      setTranscriptCopied(true);
      setTimeout(() => setTranscriptCopied(false), 1200);
    }
  }

  // Download the transcript as a .txt file (BOM keeps Arabic right in Notepad/Excel).
  function downloadTranscript() {
    const text = buildTranscriptText();
    if (!text.trim()) return;
    const blob = new Blob(["\uFEFF" + text], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    const safe = String(currentTitle || "conversation").replace(/[\\/:*?"<>|]/g, "_").slice(0, 60) || "conversation";
    a.href = url;
    a.download = `${safe}.txt`;
    document.body.appendChild(a);
    a.click();
    a.remove();
    setTimeout(() => URL.revokeObjectURL(url), 5000);
  }

  // P01: server-side export (own tenant, first 2000 messages) as a file download.
  async function exportConversation(format: "md" | "json") {
    if (!selectedId) return;
    try {
      const blob = await apiFetchBlob(`/conversations/${selectedId}/export?format=${format}`);
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = `conversation-${String(selectedId).slice(0, 8)}.${format}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 5000);
    } catch (err) {
      setError(friendlyError(err) || t("exportFailed"));
    }
  }

  function scrollToLatest() {
    const box = messagesRef.current;
    if (!box) return;
    box.scrollTo({ top: box.scrollHeight, behavior: scrollBehavior() });
    setNewBelow(false);
  }

  function updatePending(localId: string, patch: Partial<PendingAttachment>) {
    setPendingAtts((prev) => prev.map((p) => (p.localId === localId ? { ...p, ...patch } : p)));
  }

  function removePending(localId: string) {
    setPendingAtts((prev) => {
      const item = prev.find((p) => p.localId === localId);
      if (item?.previewUrl) URL.revokeObjectURL(item.previewUrl);
      return prev.filter((p) => p.localId !== localId);
    });
  }

  function addAttachmentFiles(files: File[]) {
    const imageCount = pendingAttsRef.current.filter((p) => p.kind === "image").length;
    let imagesSeen = imageCount;
    for (const file of files) {
      const kind = classifyFile(file);
      if (kind === "unsupported") {
        setError(t("attachmentUnsupported"));
        continue;
      }
      if (kind === "image") {
        imagesSeen += 1;
        if (imagesSeen > MAX_IMAGES_PER_MESSAGE) {
          setError(t("attachmentTooManyImages"));
          continue;
        }
        if (file.size > MAX_IMAGE_BYTES * 2) {
          // Downscale usually halves size; only reject clearly unrecoverable files up front.
        }
      }
      const precheck = precheckFile(file, kind);
      if (precheck) {
        setError(t(precheck === "empty" ? "attachmentEmpty" : "attachmentTooLarge"));
        continue;
      }
      const localId = nextLocalId();
      const pending: PendingAttachment = {
        localId,
        kind,
        filename: file.name,
        mime_type: (kind === "document" ? resolveDocMime(file) : null) || file.type || "application/octet-stream",
        size_bytes: file.size,
        status: "uploading",
        previewUrl: kind === "image" ? URL.createObjectURL(file) : undefined,
        file,
      };
      setPendingAtts((prev) => [...prev, pending]);
      uploadPending(pending);
    }
  }

  function uploadPending(p: PendingAttachment) {
    if (!p.file) return;
    const origin = captureEditor();
    const stillOwner = () => ownsEditor(origin);
    if (!stillOwner()) return;
    const upload = p.kind === "image"
      ? uploadChatImage(p.file, stillOwner).then((r) => ({ attachment_id: r.attachment_id, mime_type: r.mime_type }))
      : uploadDocumentAttachment(origin.project, p.file, stillOwner).then((r) => ({ document_id: r.document_id }));
    upload
      .then((ids) => { if (ownsEditor(origin)) updatePending(p.localId, { ...ids, status: "ready" }); })
      .catch((err) => {
        if (!ownsEditor(origin)) return;
        updatePending(p.localId, { status: "error" });
        setError(err instanceof Error && err.message === "image_too_large" ? t("attachmentTooLarge") : friendlyError(err));
      });
  }

  function retryPending(localId: string) {
    const p = pendingAttsRef.current.find((x) => x.localId === localId);
    if (!p || p.status !== "error") return;
    updatePending(localId, { status: "uploading" });
    uploadPending(p);
  }

  async function handleSend(e: React.FormEvent) {
    e.preventDefault();
    const submittedSnapshot = contentRef.current;
    const text = submittedSnapshot.trim();
    const readyAtts = pendingAttsRef.current.filter((p) => p.status === "ready");
    const anyUploading = pendingAttsRef.current.some((p) => p.status === "uploading");
    const origin = captureEditor();
    if ((!text && !readyAtts.length) || !projectId || sendingOrigin.current || anyUploading || !ownsEditor(origin)) return;
    const sentViaVoice = voiceDraftRef.current;
    voiceDraftRef.current = false;
    setVoiceAutoplayId(null);
    const body = text || String(readyAtts[0]?.filename || "مرفق");
    const attachments = buildMessageAttachments(readyAtts);
    sendingOrigin.current = origin;
    setSending(true);
    setError(null);
    forceScrollRef.current = true;
    try {
      const outcome = await postMessage(origin, body, attachments, sentViaVoice);
      if (outcome === "abandoned") return;
      rememberFailure(origin.project, origin.id, outcome === "failed" ? { text: body, attachments } : null);
      if (!ownsEditor(origin)) return;
      if (readyAtts.length) {
        const consumed = new Set(readyAtts.map((attachment) => attachment.localId));
        readyAtts.forEach((attachment) => { if (attachment.previewUrl) URL.revokeObjectURL(attachment.previewUrl); });
        setPendingAtts((current) => current.filter((attachment) => !consumed.has(attachment.localId)));
      }
      if (ownsEditor(origin, true) && (text || outcome === "sent")) finishSubmittedDraft(origin, outcome === "sent");
    } finally {
      sendingOrigin.current = null;
      if (mounted.current && draftSession.isCurrent()) setSending(false);
    }
  }

  // Never start a follow-on write from a superseded editor. A message already
  // submitted belongs to its original thread; do not move its result or retry to another.
  async function postMessage(
    origin: ReturnType<typeof captureEditor>, body: string, attachments: Record<string, unknown>[], sentViaVoice: boolean,
  ): Promise<"sent" | "failed" | "abandoned"> {
    try {
      if (!ownsEditor(origin, true)) return "abandoned";
      if (!origin.draft || origin.draft.text !== contentRef.current || !sameDraft(draftSession.snapshot(origin.id), origin.draft)) {
        setError(t("checkLatestDraftBeforeSending"));
        return "abandoned";
      }
      if (origin.id === "new") {
        const created = await apiFetch<{ id: string }>("/conversations", { method: "POST", body: JSON.stringify({ project_id: origin.project }) });
        const movingDraft = origin.draft;
        if (!draftSession.recordRecovery(origin.project, { id: created.id, reason: "pending", attempted: movingDraft })) {
          showEmptyCreated(origin.project, created.id, "destinationUncertain", movingDraft);
          return "abandoned";
        }
        const result = await draftSession.moveNewDraft(created.id, movingDraft, () => ownsEditor(origin, true));
        const assignedDraft = draftSession.snapshot(created.id);
        const movedTextVerified = movingDraft.text.trim()
          ? sameDraft(assignedDraft, movingDraft) && sameDraft(draftSession.snapshot("new"), { tick: 0, writer: "", text: "" })
          : assignedDraft?.text === "" && sameDraft(draftSession.snapshot("new"), movingDraft);
        if (result !== "moved" || !ownsEditor(origin, true) || !movedTextVerified) {
          showEmptyCreated(origin.project, created.id, result === "moved" ? "cleanupUncertain" : result, movingDraft);
          return "abandoned";
        }
        origin.id = created.id;
        origin.temporaryDraft = movingDraft;
        origin.draft = assignedDraft;
        draftConvRef.current = origin.id;
        draftSnapshotRef.current = assignedDraft;
        setSelectedId(origin.id);
      }
      const id = origin.id;
      setHighlightId(null);
      await apiFetch(`/conversations/${id}/messages`, { method: "POST", body: JSON.stringify({ content: body, attachments }) });
      if (!ownsEditor(origin)) return "sent";
      try {
        const loaded = await loadMessages(id);
        if (!ownsEditor(origin)) return "sent";
        setMessages(loaded);
        await markRead(id, false);
        if (!ownsEditor(origin)) return "sent";
        if (sentViaVoice) {
          const lastReply = [...loaded].reverse().find((m) => m.sender_type !== "user");
          if (lastReply) setVoiceAutoplayId(String(lastReply.id));
        }
        await onReload();
      } catch (err) {
        if (ownsEditor(origin)) setError(friendlyError(err));
      }
      return "sent";
    } catch (err) {
      if (ownsEditor(origin)) setError(friendlyError(err));
      return "failed";
    }
  }

  function dismissFailedSend() {
    const origin = captureEditor();
    if (!failedSend || !ownsEditor(origin)) return;
    if (!contentRef.current.trim() && failedSend.attachments.length === 0) updateComposer(failedSend.text);
    rememberFailure(origin.project, origin.id, null);
  }

  async function retryFailedSend() {
    const origin = captureEditor();
    if (!failedSend || sendingOrigin.current || !ownsEditor(origin)) return;
    const initialId = origin.id;
    sendingOrigin.current = origin;
    setSending(true);
    setError(null);
    forceScrollRef.current = true;
    try {
      const outcome = await postMessage(origin, failedSend.text, failedSend.attachments, false);
      if (outcome === "abandoned") return;
      if (origin.id !== initialId) rememberFailure(origin.project, initialId, null);
      rememberFailure(origin.project, origin.id, outcome === "failed" ? failedSend : null);
      if (outcome === "sent" && ownsEditor(origin, true) && contentRef.current.trim() === failedSend.text.trim())
        finishSubmittedDraft(origin, outcome === "sent");
    } finally {
      sendingOrigin.current = null;
      if (mounted.current && draftSession.isCurrent()) setSending(false);
    }
  }

  // Long-press (touch) or right-click (desktop) opens the bubble's action menu.
  function bubbleLongPressProps(id: string) {
    return {
      onTouchStart: () => {
        longPressRef.current = window.setTimeout(() => setMsgMenuFor(id), 500);
      },
      onTouchEnd: () => {
        if (longPressRef.current) { window.clearTimeout(longPressRef.current); longPressRef.current = null; }
      },
      onTouchMove: () => {
        if (longPressRef.current) { window.clearTimeout(longPressRef.current); longPressRef.current = null; }
      },
      onContextMenu: (e: React.MouseEvent) => {
        e.preventDefault();
        setMsgMenuFor(id);
      },
    };
  }

  async function togglePin(id: string, pinned: boolean) {
    setError(null);
    try {
      await apiFetch(`/conversations/${id}/pin`, { method: "POST", body: JSON.stringify({ pinned }) });
      await onReload();
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  async function submitRename(e: React.FormEvent) {
    e.preventDefault();
    if (!renameTarget || !renameTarget.value.trim()) return;
    setError(null);
    try {
      await apiFetch(`/conversations/${renameTarget.id}`, { method: "PATCH", body: JSON.stringify({ title: renameTarget.value.trim() }) });
      setRenameTarget(null);
      await onReload();
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  async function handleDelete() {
    if (!confirmDeleteId) return;
    setError(null);
    try {
      await apiFetch(`/conversations/${confirmDeleteId}`, { method: "DELETE" });
      if (selectedId === confirmDeleteId) startDraft();
      setConfirmDeleteId(null);
      await onReload();
    } catch (err) {
      // Close the dialog so the error banner behind it is visible and the user
      // is not stuck on a modal that cannot succeed.
      setConfirmDeleteId(null);
      setError(friendlyError(err));
    }
  }

  const current = conversations.find((c) => String(c.id) === selectedId);
  const currentTitle = selectedId ? String(current?.title || t("newChat")) : t("newChat");

  const openingEmptyCreated = useRef(false);
  async function openEmptyCreated(recovery: DraftRecovery) {
    const { id, attempted } = recovery;
    const origin = captureEditor();
    if (!mounted.current || !draftSession.isCurrent() || sendingOrigin.current || openingEmptyCreated.current) return;
    const nothingLost = () => {
      const current = draftSession.snapshot(origin.id);
      if (sendingOrigin.current || pendingAttsRef.current.length !== 0 || !current ||
          contentRef.current !== current.text || !sameDraft(current, draftSnapshotRef.current)) return false;
      return !current.text || (origin.id === "new" && sameDraft(current, attempted));
    };
    const refuseIfUnsafe = () => {
      if (nothingLost()) return false;
      setRecoveryError({ id, message: t("keepUnsentBeforeOpening") });
      return true;
    };
    if (refuseIfUnsafe()) return;
    openingEmptyCreated.current = true;
    const seq = ++openSeqRef.current;
    try {
      const loaded = await loadMessages(id);
      if (seq !== openSeqRef.current || !mounted.current || !draftSession.isCurrent() || projectRef.current !== origin.project ||
          draftConvRef.current !== origin.id || editorEpoch.current !== origin.generation) return;
      if (editorRevision.current !== origin.revision || refuseIfUnsafe()) {
        setRecoveryError({ id, message: t("keepUnsentBeforeOpening") });
        return;
      }
      const destination = draftSession.snapshot(id);
      if (!destination || (recovery.reason !== "pending" && origin.id === "new" && !contentRef.current && draftSession.recoverExact("new", attempted) &&
          !sameDraft(destination, attempted))) {
        setRecoveryError({ id, message: t("checkUnconfirmedDestination") });
        return;
      }
      setRecoveryError(null);
      forceScrollRef.current = true;
      swapDraft(id, destination);
      setSelectedId(id);
      setMessages(loaded);
      setMessagesError(false);
      setUnreadDividerId(null);
      setRenameTarget(null);
      setHighlightId(null);
      setView("chat");
      if (recovery.reason !== "pending") dismissEmptyCreated(origin.project, id);
      focusComposer();
    } catch (err) {
      if (seq === openSeqRef.current && mounted.current && draftSession.isCurrent() && projectRef.current === origin.project)
        setRecoveryError({ id, message: friendlyError(err) });
    } finally {
      openingEmptyCreated.current = false;
    }
  }

  const visibleDraftRecovery = draftRecovery && emptyCreated?.id === draftRecovery.id &&
    projectId === draftRecovery.project && draftSession.isCurrent() ? draftRecovery : null;

  function readSavedDraftCopies(project: string, recovery: DraftRecovery, scan: ReturnType<typeof draftSession.readRecoveries>): CopyReview {
    const source = draftSession.snapshot("new")?.text || draftSession.recoverExact("new", recovery.attempted)?.text || null;
    const destination = draftSession.snapshot(recovery.id)?.text || draftSession.recoverExact(recovery.id, recovery.attempted)?.text || null;
    const storedAttempt = scan.records.find((record) => record.id === recovery.id && sameDraft(record.attempted, recovery.attempted));
    const savedAttempt = storedAttempt?.attempted.text || null;
    return { project, id: recovery.id, source, destination, scanComplete: scan.complete,
      savedAttempt: savedAttempt !== source && savedAttempt !== destination ? savedAttempt : null };
  }

  function closeDraftCopyReview() {
    copyReviewSelection.current = null;
    setRecoveryReadView((old) => old.preview ? { ...old, preview: null } : old);
  }

  function reviewSavedDraftCopies() {
    if (!emptyCreated || !draftSession.isCurrent() || projectRef.current !== projectId) return;
    if (visibleDraftRecovery) { closeDraftCopyReview(); return; }
    copyReviewSelection.current = { project: projectId, recovery: emptyCreated };
    refreshRecoveries(projectId);
  }

  function retryRecoveryScan() {
    if (projectRef.current === projectId) refreshRecoveries(projectId);
  }

  function restoreDismissedRecoveries() {
    setDismissedRecoveries((old) => ({ ...old, [projectId]: [] }));
    closeDraftCopyReview();
    setRecoveryError(null);
    refreshRecoveries(projectId);
  }

  const banner = (
    <>
      {(recoveryReadView.incomplete[projectId] || visibleDraftRecovery?.scanComplete === false) && draftSession.isCurrent() && <StateBanner tone="info"
        message={t("draftRecoveryScanIncomplete")} retryLabel={t("checkSavedDraftAttempts")} onRetry={retryRecoveryScan} />}
      {emptyCreated && <div className="draft-recovery-panel">
        <div role="status" aria-live="polite">
          <strong>{t(emptyCreated.reason === "pending" ? "newChatSendUnconfirmed" : "emptyChatCreatedUnsent")}</strong>
          {emptyCreated.reason === "destinationUncertain" && <p>{t("checkUnconfirmedDestination")}</p>}
          {emptyCreated.reason === "cleanupUncertain" && <p>{t("checkUnsentDraftCopies")}</p>}
          {emptyCreated.reason === "pending" && <p>{t("draftRecoveryNoDeliveryDetails")}</p>}
        </div>
        {recoveryOptions.length === 1 && allRecoveryOptions.length > 1 && <p>{t("draftRecoveryAttemptPosition")
          .replace("{n}", String(attemptPosition(emptyCreated.id))).replace("{total}", String(allRecoveryOptions.length))}</p>}
        {recoveryOptions.length > 1 && <ul className="draft-recovery-options" aria-label={t("draftRecoveryAttempts")}>
          {recoveryOptions.map((option) => <li key={option.id}>
            <Button variant="secondary" data-recovery-attempt={option.id} aria-pressed={emptyCreated.id === option.id} onClick={() => {
              openSeqRef.current += 1;
              closeDraftCopyReview();
              setRecoveryError(null);
              setSelectedRecoveries((old) => ({ ...old, [projectId]: option.id }));
            }}>
              <strong>{t("draftRecoveryAttempt").replace("{n}", String(attemptPosition(option.id)))}</strong>
              <span>{t(option.reason === "pending" ? "draftDeliveryUnverified" : "draftDeliveryNotSent")}</span>
            </Button>
          </li>)}
        </ul>}
        <div className="draft-recovery-actions">
          <Button variant="secondary" onClick={() => { void openEmptyCreated(emptyCreated); }}>{t(emptyCreated.reason === "pending" ? "openRecoveryChat" : "openEmptyChat")}</Button>
          <Button variant="secondary" aria-expanded={Boolean(visibleDraftRecovery)} onClick={reviewSavedDraftCopies}>{t("reviewDraftCopies")}</Button>
          <Button variant="secondary" aria-label={t("dismissBanner")} onClick={() => dismissEmptyCreated(projectId, emptyCreated.id)}>×</Button>
        </div>
        {recoveryError?.id === emptyCreated.id && <p role="alert" className="draft-recovery-alert">{recoveryError.message}</p>}
        {visibleDraftRecovery && <section aria-label={t("reviewDraftCopies")} tabIndex={0} className="draft-copy-review">
          {visibleDraftRecovery.savedAttempt && <>
            <strong>{t("draftSavedAtAttempt")}</strong>
            <p dir="auto">{visibleDraftRecovery.savedAttempt}</p>
          </>}
          <strong>{t("originalSavedDraftCopy")}</strong>
          <p dir="auto">{visibleDraftRecovery.source ?? t("unverifiedDraftCopy")}</p>
          <strong>{t("newChatSavedDraftCopy")}</strong>
          <p dir="auto">{visibleDraftRecovery.destination ?? t("unverifiedDraftCopy")}</p>
        </section>}
        {hasDismissedRecovery && <div className="draft-recovery-actions">
          <Button variant="secondary" onClick={restoreDismissedRecoveries}>{t("reviewDismissedDraftNotices")}</Button>
        </div>}
      </div>}
      {!emptyCreated && hasDismissedRecovery && <Button variant="secondary" onClick={restoreDismissedRecoveries}>{t("reviewDismissedDraftNotices")}</Button>}
      {error && <StateBanner tone="error" message={error} onDismiss={() => setError(null)} dismissLabel={t("dismissBanner")} />}
      {!projectId && <StateBanner tone="info" message={t("selectProjectFirst")} />}
    </>
  );

  const confirm = (
    <ConfirmDialog
      open={confirmDeleteId !== null}
      title={t("confirmSensitiveTitle")}
      message={t("confirmDeleteMsg")}
      confirmLabel={t("confirm")}
      cancelLabel={t("cancel")}
      onCancel={() => setConfirmDeleteId(null)}
      onConfirm={handleDelete}
    />
  );

  if (view === "chat") {
    return (
      <div className="conv-view">
        {banner}
        <section className={`card conv-chat${dropActive ? " conv-chat-drop" : ""}`} onDragEnter={handleDragEnter} onDragOver={handleDragOver} onDragLeave={handleDragLeave} onDrop={handleDrop}>
          {dropActive && (
            <div className="conv-drop-overlay" aria-hidden="true">
              <span className="conv-drop-hint">{t("dropFilesHint")}</span>
            </div>
          )}
          <div className="conv-header">
            {/* the owner (2026-12-05): the title itself is the back control - no separate
                "back" word; the chevron gives the affordance. */}
            <button type="button" className="conv-back" onClick={() => { saveDraft(); setView("list"); }} aria-label={t("back")}>
              <IconCaret className="conv-back-icon" />
              <span className="conv-title" dir="auto">{currentTitle}</span>
            </button>
            {renameTarget && renameTarget.id === selectedId ? (
              <form onSubmit={guardedSubmit("conv:submitRename:1", submitRename)} className="conv-rename-form">
                <input className="input" dir="auto" autoFocus maxLength={200} value={renameTarget.value} onChange={(e) => setRenameTarget({ id: selectedId, value: e.target.value })} onKeyDown={(e) => { if (isEscapeDismiss(e)) setRenameTarget(null); }} aria-label={t("renameConv")} />
                <Button type="submit" className="btn btn-primary btn-mini" disabled={!renameTarget.value.trim()}>{t("save")}</Button>
                <Button type="button" variant="secondary" className="btn btn-secondary btn-mini" onClick={() => setRenameTarget(null)}>{t("cancel")}</Button>
              </form>
            ) : (
              <>
                {selectedId && (
                  <button type="button" className="icon-btn conv-secondary" aria-label={t("renameConv")} title={t("renameConv")} onClick={() => setRenameTarget({ id: selectedId, value: String(current?.title || "") })}>
                    ✎
                  </button>
                )}
                {selectedId && messages.length > 0 && (
                  <button type="button" className="icon-btn icon-btn-auto conv-secondary" aria-label={t("copyTranscript")} title={t("copyTranscript")} onClick={() => void copyTranscript()}>
                    {transcriptCopied ? t("copiedMsg") : "⧉"}
                  </button>
                )}
                {selectedId && messages.length > 0 && (
                  <button type="button" className="icon-btn conv-secondary" aria-label={t("downloadTranscript")} title={t("downloadTranscript")} onClick={downloadTranscript}>
                    ⬇
                  </button>
                )}
                {selectedId && messages.length > 0 && (
                  <button type="button" className="icon-btn conv-secondary" aria-label={t("exportConvMd")} title={t("exportConvMd")} onClick={() => void exportConversation("md")}>
                    MD
                  </button>
                )}
                {selectedId && messages.length > 0 && (
                  <button type="button" className="icon-btn conv-secondary" aria-label={t("exportConvJson")} title={t("exportConvJson")} onClick={() => void exportConversation("json")}>
                    JSON
                  </button>
                )}
                {selectedId && (
                  <ConvOverflowMenu
                    items={[
                      ...(messages.length > 0
                        ? [
                            // the owner (2026-12-05): search lives inside the overflow menu,
                            // not as a header button; the header keeps only title/back + "...".
                            { key: "search", label: t("searchInConv"), onSelect: () => setChatSearchOpen((v) => { if (v) setChatQuery(""); return !v; }) },
                          ]
                        : []),
                      { key: "rename", label: t("renameConv"), onSelect: () => setRenameTarget({ id: selectedId, value: String(current?.title || "") }) },
                      ...(messages.length > 0
                        ? [
                            // the owner (2026-12-05): output actions grouped under one "Share" entry.
                            {
                              key: "share",
                              label: t("share"),
                              children: [
                                { key: "copy", label: t("copyTranscript"), onSelect: () => void copyTranscript() },
                                { key: "download", label: t("downloadTranscript"), onSelect: downloadTranscript },
                                { key: "md", label: t("exportConvMd"), onSelect: () => void exportConversation("md") },
                                { key: "json", label: t("exportConvJson"), onSelect: () => void exportConversation("json") },
                                ...(onMakeSkill ? [{ key: "skill", label: skillBusy ? t("makeSkillBusy") : t("makeSkill"), onSelect: () => void makeSkill() }] : []),
                              ],
                            },
                          ]
                        : []),
                    ]}
                  />
                )}
              </>
            )}
          </div>
          {selectedId && messages.length > 0 && onMakeSkill && (
            <div className="conv-skill-row conv-secondary">
              <Button type="button" variant="secondary" className="btn btn-secondary btn-mini" disabled={skillBusy} onClick={() => void makeSkill()}>
                {skillBusy ? t("makeSkillBusy") : t("makeSkill")}
              </Button>
            </div>
          )}
          {chatSearchOpen && (
            <div className="conv-chat-search">
              <input
                type="search"
                className="input"
                dir="auto"
                autoFocus
                value={chatQuery}
                onChange={(e) => setChatQuery(e.target.value)}
                onKeyDown={(e) => {
                  if (isEscapeDismiss(e)) {
                    setChatQuery("");
                    setChatSearchOpen(false);
                  }
                }}
                placeholder={t("searchInConv")}
                aria-label={t("searchInConv")}
                data-chat-search="true"
              />
              {chatQueryTrim && (
                <span className="conv-chat-search-count" role="status" dir={bubbleTimeDir(lang)}>
                  {localizeDigits(visibleMessages.length, lang)}
                  <span className="sr-only">{t("searchMatches")}</span>
                </span>
              )}
            </div>
          )}
          <div className="conv-messages" ref={messagesRef} onScroll={handleMessagesScroll} role="log" aria-live="polite" aria-atomic="false" aria-relevant="additions" aria-label={t("messageLog")}>
            {messagesError ? (
              <div className="conv-load-fail" role="alert">
                <p>{t("loadMessagesFailed")}</p>
                <Button type="button" className="btn btn-secondary btn-mini" onClick={() => void retryMessages()}>{t("retryLoad")}</Button>
              </div>
            ) : messages.length === 0 ? (
              <div className="conv-empty">
                <IconChat width={28} height={28} />
                <p>{t("startChatHint")}</p>
              </div>
            ) : (
              visibleMessages.map((m, i) => {
                const mine = m.sender_type === "user";
                const atts = Array.isArray(m.attachments) ? (m.attachments as Row[]) : [];
                const sources = atts.filter((a) => a && a.type === "grounding_source");
                const draftCard = mine ? null : localDraftReviewCard(atts);
                const draftFixtureContent = atts.some((a) => a?.type === "local_gmail_draft_preview");
                const thisDay = dayKey(m.created_at);
                const prevDay = i > 0 ? dayKey(visibleMessages[i - 1].created_at) : null;
                const showDivider = thisDay !== "" && thisDay !== prevDay;
                const showUnreadDivider = unreadDividerId !== null && String(m.id) === unreadDividerId;
                return (
                  <React.Fragment key={String(m.id)}>
                    {showUnreadDivider && (
                      <div className="conv-unread-divider" role="separator" aria-label={t("unreadMessages")}>
                        <span>{t("unreadMessages")}</span>
                      </div>
                    )}
                    {showDivider && (
                      <div className="msg-day" role="separator">
                        <span className="msg-day-label">{dayLabel(m.created_at, Date.now(), t, lang)}</span>
                      </div>
                    )}
                    <div id={`msg-${String(m.id)}`} className={`msg ${mine ? "msg-mine" : "msg-agent"} ${highlightId === String(m.id) ? "msg-flash" : ""}`} {...bubbleLongPressProps(String(m.id))}>
                      <span className="msg-who">{mine ? t("senderYou") : t("senderA30")}</span>
                      <span dir="auto" className={`msg-text ${String(m.content).length > LONG_MSG_CHARS && !expandedMsgs.has(String(m.id)) ? "msg-text-clamped" : ""}`}>{chatQueryTrim ? <Highlighted text={String(m.content)} marks={findMarks(String(m.content), chatQueryTrim)} /> : <Linkified text={String(m.content)} />}</span>
                      {String(m.content).length > LONG_MSG_CHARS && (
                        <button type="button" className="msg-more-btn" onClick={() => toggleMsgExpanded(String(m.id))}>
                          {expandedMsgs.has(String(m.id)) ? t("showLess") : t("showMore")}
                        </button>
                      )}
                      <MemoAttachments attachments={atts} />
                      {!mine && !draftFixtureContent && <TtsPlayButton text={String(m.content)} autoplay={voiceAutoplayId === String(m.id)} soon={FEATURE_SOON.ttsListen} />}
                      {draftCard && selectedId && <LocalDraftReviewAction key={draftCard.id} conversationId={selectedId} card={draftCard} ar={lang === "ar"} />}
                      {sources.length > 0 && <MessageSources sources={sources} />}
                      <button
                        type="button"
                        dir={bubbleTimeDir(lang)}
                        className="msg-time msg-time-btn"
                        title={t("toggleFullTime")}
                        aria-label={t("toggleFullTime")}
                        onClick={() => toggleFullTime(String(m.id))}
                      >
                        {fullTimeMsgs.has(String(m.id)) ? bubbleFullTime(m.created_at, lang) : bubbleTime(m.created_at, lang)}
                      </button>
                      <MessageActions msgId={String(m.id)} text={String(m.content)} open={msgMenuFor === String(m.id)} onOpenChange={setMsgOpen} />
                    </div>
                  </React.Fragment>
                );
              })
            )}
            {sendingHere && (
            <div className="msg msg-agent msg-typing" role="status" aria-label={t("typingDots")}>
              <span className="msg-who">{t("senderA30")}</span>
              <span className="typing-dots" aria-hidden="true"><span>.</span><span>.</span><span>.</span></span>
            </div>
          )}
          {sendingHere && <WakingHint active delayMs={12000} />}
          {failedSend && (
              <div className="msg msg-mine msg-failed" {...bubbleLongPressProps("local-failed")}>
                <span className="msg-who">{t("senderYou")} · {t("sendFailed")}</span>
                <span dir="auto" className="msg-text">{failedSend.text}</span>
                {/* Retry resends these attachments too, so the failed bubble shows them. */}
                <MessageAttachments attachments={failedSend.attachments} />
                <MessageActions
                  text={failedSend.text}
                  failed
                  msgId="local-failed"
                  open={msgMenuFor === "local-failed"}
                  onOpenChange={setMsgOpen}
                  onRetry={retryFailedSend}
                  onDismiss={dismissFailedSend}
                />
                <FailedSendActions busy={sending} onRetry={retryFailedSend} onDismiss={dismissFailedSend} />
              </div>
            )}
          </div>
          {(showScrollBottom || newBelow) && (
            <button type="button" className={`scroll-bottom-btn ${newBelow ? "scroll-bottom-new" : ""}`} onClick={scrollToLatest}>
              {newBelow ? t("newMessagesBelow") : t("scrollToLatest")} ↓
            </button>
          )}
          <OfflineQueue online={online} waiting={failedSend ? 1 : 0} />
          <AttachmentChips items={pendingAtts} onRemove={removePending} onRetry={retryPending} />
          <form onSubmit={guardedSubmit("conv:handleSend:2", handleSend)} className="conv-composer">
            <AttachButton disabled={!projectId || sending} onFiles={addAttachmentFiles} />
            <VoiceRecorderButton
              disabled={!projectId || sending}
              captureOwner={() => { const origin = captureEditor(); return () => ownsEditor(origin, true); }}
              onText={(text) => {
                voiceDraftRef.current = true;
                updateComposer((prev) => (prev.trim() ? `${prev.trim()} ${text}` : text));
              }}
              onError={(message) => setError(message)}
            />
            <textarea
              ref={composerRef}
              className="input conv-input"
              dir="auto"
              enterKeyHint="send"
              aria-label={t("messagePlaceholder")}
              rows={1}
              value={content}
              onChange={(e) => updateComposer(e.target.value)}
              onPaste={(e) => {
                // Pasted images/files become attachments instead of a broken blob URL.
                const files = Array.from(e.clipboardData?.files || []);
                if (!files.length) return;
                e.preventDefault();
                if (!sending) addAttachmentFiles(files);
              }}
              onKeyDown={(e) => {
                // Enter sends; Shift+Enter inserts a newline.
                if (isPlainEnterSubmit(e)) {
                  e.preventDefault();
                  e.currentTarget.form?.requestSubmit();
                }
              }}
              placeholder={t("messagePlaceholder")}
              title={t("composerHint")}
              disabled={!projectId}
            />
            <Button type="submit" disabled={!projectId || sending || (!content.trim() && !pendingAtts.some((p) => p.status === "ready")) || pendingAtts.some((p) => p.status === "uploading")}>{t("send")}</Button>
          </form>
        </section>
        {confirm}
      </div>
    );
  }

  const searching_ = query.trim().length > 0;
  return (
    <div className="conv-view">
      {banner}
      <section className="card conv-list-card" ref={listRef}>
        <div className="conv-toolbar">
          <div className="conv-search-wrap">
            <input
              ref={searchInputRef}
              type="search"
              className="input conv-search"
              data-chat-search="true"
              dir="auto"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              onKeyDown={(e) => {
                if (e.key === "ArrowDown" || e.key === "ArrowUp") {
                  const count = (hits || []).length;
                  if (count) {
                    e.preventDefault();
                    setActiveHit((i) => (e.key === "ArrowDown" ? Math.min(i + 1, count - 1) : Math.max(i - 1, 0)));
                  }
                  return;
                }
                if (e.key === "Enter") {
                  const target = (hits || [])[activeHit] ?? (hits || [])[0];
                  if (target) {
                    if (!isPlainEnterSubmit(e)) return;
                    e.preventDefault();
                    void openConversation(target.conversation_id, target.message_id);
                  }
                  return;
                }
                if (!isEscapeDismiss(e)) return;
                // A row menu owns this Escape: its document handler closes it, and
                // the query must survive (React's onKeyDown fires before it).
                if (menuId !== null) return;
                if (query) setQuery("");
                else searchInputRef.current?.blur();
              }}
              placeholder={t("searchConvs")}
              aria-label={t("searchConvs")}
              aria-activedescendant={hits && hits[activeHit] ? `conv-hit-${hits[activeHit].conversation_id}` : undefined}
              disabled={!projectId}
            />
            {query && (
              <button
                type="button"
                className="conv-search-clear"
                aria-label={t("clearSearch")}
                title={t("clearSearch")}
                onClick={() => { setQuery(""); searchInputRef.current?.focus(); }}
              >
                ×
              </button>
            )}
          </div>
          <Button onClick={() => { if (onNewChatRequest) onNewChatRequest(); else { startDraft(); setView("chat"); } }} disabled={!projectId}>+ {t("newChat")}</Button>
        </div>

        {searching_ ? (
          <div className="conv-list" aria-live="polite">
            {searchMode === "text+ai" && hits && hits.length > 0 && <div className="conv-note"><Badge>{t("searchExpanded")}</Badge></div>}
            {searching && !hits && <p className="muted-text">{t("loadingData")}</p>}
            {hits && hits.length === 0 && !searching && <p className="muted-text conv-empty-note">{t("noResults")}</p>}
            {(hits || []).map((h, hi) => {
              const hitConv = conversations.find((c) => String(c.id) === h.conversation_id);
              void draftsVersion; // re-read storage after every draft change
              let hitDraft = "";
              hitDraft = draftSession.read(String(h.conversation_id)).trim();
              return (
                <button key={h.conversation_id} id={`conv-hit-${h.conversation_id}`} type="button" className={`conv-row conv-row-btn${hi === activeHit ? " conv-hit-active" : ""}`} onClick={() => openConversation(h.conversation_id, h.message_id)}>
                  <span className="conv-avatar" aria-hidden="true">{(h.title.trim()[0] || "?").toUpperCase()}</span>
                  <span className="conv-main">
                    <span className="conv-title-line" dir="auto">{h.title}</span>
                    <span className="conv-snippet" dir="auto"><Highlighted text={h.snippet} marks={h.marks} /></span>
                  </span>
                  {hitConv && <span className="conv-time">{relativeTime(hitConv.last_message_at || hitConv.created_at, t, lang)}</span>}
                  {hitDraft && <span className="conv-draft-chip">{t("draftBadge")}</span>}
                  {hitConv && Number(hitConv.unread_count || 0) > 0 && selectedId !== h.conversation_id && (
                    <span className="conv-unread" role="status" aria-label={`${localizeDigits(Number(hitConv.unread_count), lang)} ${t("unreadLabel")}`}>{Number(hitConv.unread_count) > 9 ? `${localizeDigits(9, lang)}+` : localizeDigits(Number(hitConv.unread_count), lang)}</span>
                  )}
                </button>
              );
            })}
          </div>
        ) : (
          <div className="conv-list">
            {conversations.length === 0 && loading && <SkeletonList />}
            {conversations.length === 0 && !loading && <EmptyState message={t("noConversations")} actionLabel={`+ ${t("newChat")}`} actionDisabled={!projectId} onAction={() => { if (onNewChatRequest) onNewChatRequest(); else { startDraft(); setView("chat"); } }} />}
            {sortedConversations.map((c) => {
              const id = String(c.id);
              const renaming = renameTarget?.id === id;
              const preview = String(c.last_message || "");
              const when = relativeTime(c.last_message_at || c.created_at, t, lang);
              return (
                <div key={id} className={`conv-row${selectedId === id ? " conv-row-active" : ""}`} {...rowLongPressProps(id)}>
                  {renaming ? (
                    <form onSubmit={guardedSubmit("conv:submitRename:3", submitRename)} className="conv-rename-form conv-rename-row">
                      <input className="input" dir="auto" autoFocus maxLength={200} value={renameTarget.value} onChange={(e) => setRenameTarget({ id, value: e.target.value })} onKeyDown={(e) => { if (isEscapeDismiss(e)) setRenameTarget(null); }} aria-label={t("renameConv")} />
                      <Button type="submit" className="btn btn-primary btn-mini" disabled={!renameTarget.value.trim()}>{t("save")}</Button>
                      <button type="button" className="icon-btn" aria-label={t("cancel")} onClick={() => setRenameTarget(null)}><IconClose /></button>
                    </form>
                  ) : (
                    <>
                      <button type="button" className="conv-row-btn" aria-current={selectedId === id ? "true" : undefined} onClick={() => openConversation(id)}>
                        <span className="conv-avatar" aria-hidden="true">{(String(c.title || "?").trim()[0] || "?").toUpperCase()}</span>
                        <span className="conv-main">
                          <span className="conv-title-line" dir="auto">{isPinned(c) && <span className="conv-pin" role="img" aria-label={t("pinnedConv")} title={t("pinnedConv")}><IconPin width={13} height={13} /></span>}{String(c.title)}</span>
                          <span className="conv-preview" dir="auto">
                            {(() => {
                              void draftsVersion; // re-read storage after every draft change
                              let draft = "";
                              draft = draftSession.read(id).trim();
                              if (draft) return <><span className="conv-draft-prefix">{t("draftPrefix")}</span>{draft}</>;
                              return preview ? (c.last_message_sender === "user" ? t("youPrefix") : "") + preview : "\u00a0";
                            })()}
                          </span>
                        </span>
                        <span className="conv-time">{when}</span>
                        {Number(c.unread_count || 0) > 0 && selectedId !== id && (
                          <span className="conv-unread" role="status" aria-label={`${localizeDigits(Number(c.unread_count), lang)} ${t("unreadLabel")}`}>{Number(c.unread_count) > 9 ? `${localizeDigits(9, lang)}+` : localizeDigits(Number(c.unread_count), lang)}</span>
                        )}
                      </button>
                      <div className="conv-menu-wrap">
                        <button type="button" className="conv-menu-btn" aria-label={t("rowMenu")} aria-haspopup="menu" aria-expanded={menuId === id} onClick={() => setMenuId(menuId === id ? null : id)}>
                          ⋯
                        </button>
                        {menuId === id && (
                          <div className="conv-menu" role="menu">
                            <button type="button" role="menuitem" onClick={() => { setMenuId(null); void togglePin(id, !isPinned(c)); }}>{isPinned(c) ? t("unpinConv") : t("pinConv")}</button>
                            <button type="button" role="menuitem" onClick={() => { setMenuId(null); setRenameTarget({ id, value: String(c.title || "") }); }}>{t("renameConv")}</button>
                            <button type="button" role="menuitem" className="danger" onClick={() => { setMenuId(null); setConfirmDeleteId(id); }}>{t("delete")}</button>
                          </div>
                        )}
                      </div>
                    </>
                  )}
                </div>
              );
            })}
          </div>
        )}
      </section>
      {confirm}
    </div>
  );
}
