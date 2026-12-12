import React, { useEffect, useMemo, useRef, useState } from "react";
import { useI18n } from "../i18n/I18nContext";
import type { TranslationKey } from "../i18n/translations";
import { useFocusTrap } from "../components/focus";
import type { ScreenId } from "../components/chrome";
import { SCREEN_TITLE_KEY } from "../screenTitle";

export type Command = { id: string; labelKey: TranslationKey; run: () => void };

/** Case-insensitive substring match on the visible label; empty query keeps every command. */
export function filterCommands<T extends { label: string }>(items: T[], query: string): T[] {
  const q = query.trim().toLowerCase();
  return q ? items.filter((i) => i.label.toLowerCase().includes(q)) : items;
}

/**
 * Ctrl/Cmd+K opens the palette on every screen - except while a chat search box
 * (marked data-chat-search) has focus, where the key stays with chat search.
 * Ctrl/Cmd+Shift+K always opens the palette, even from inside chat search.
 */
export function isPaletteKey(e: { key: string; ctrlKey?: boolean; metaKey?: boolean; altKey?: boolean; shiftKey?: boolean; target?: unknown }, screen: ScreenId): boolean {
  void screen;
  if (!(e.ctrlKey || e.metaKey) || e.altKey || e.key.toLowerCase() !== "k") return false;
  if (e.shiftKey) return true;
  const el = e.target as HTMLElement | null;
  return !el || typeof el.closest !== "function" || !el.closest("[data-chat-search]");
}

const SCREEN_ORDER: ScreenId[] = ["dashboard", "conversations", "history", "tasks", "memory", "knowledge", "agents", "toolsApprovals", "projects", "mySpace", "budgets", "audit", "notifications", "soc", "admin", "account", "preferences"];

export function CommandPalette({ screen, onSelect, onNewChat, onRemember }: { screen: ScreenId; onSelect: (id: ScreenId) => void; onNewChat: () => void; onRemember: () => void }) {
  const { t } = useI18n();
  const [open, setOpen] = useState(false);
  const [query, setQuery] = useState("");
  const [active, setActive] = useState(0);
  const cardRef = useRef<HTMLDivElement>(null);

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!isPaletteKey(e, screen)) return;
      e.preventDefault();
      setQuery("");
      setActive(0);
      setOpen((v) => !v);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [screen]);

  const close = () => setOpen(false);
  useFocusTrap(open, () => cardRef.current, close, "input");

  const commands: Command[] = useMemo(
    () => [
      { id: "new-chat", labelKey: "w8PaletteNewChat", run: onNewChat },
      { id: "remember", labelKey: "w8PaletteRemember", run: onRemember },
      ...SCREEN_ORDER.map((id) => ({ id: `go-${id}`, labelKey: SCREEN_TITLE_KEY[id], run: () => onSelect(id) })),
    ],
    [onNewChat, onRemember, onSelect],
  );
  const rows = filterCommands(commands.map((c) => ({ ...c, label: t(c.labelKey) })), query);
  const index = Math.min(active, Math.max(rows.length - 1, 0));

  if (!open) return null;
  const choose = (i: number) => {
    const row = rows[i];
    if (!row) return;
    setOpen(false);
    row.run();
  };
  return (
    <div className="modal-backdrop w8-palette-backdrop" role="dialog" aria-modal="true" aria-label={t("w8PaletteTitle")} onMouseDown={(e) => { if (e.target === e.currentTarget) close(); }}>
      <div className="modal-card w8-palette" ref={cardRef}>
        <input
          className="input"
          role="combobox"
          aria-expanded="true"
          aria-controls="w8-palette-list"
          aria-activedescendant={rows[index] ? `w8-cmd-${rows[index].id}` : undefined}
          aria-label={t("w8PaletteTitle")}
          placeholder={t("w8PalettePlaceholder")}
          value={query}
          autoComplete="off"
          onChange={(e) => { setQuery(e.target.value); setActive(0); }}
          onKeyDown={(e) => {
            if (e.nativeEvent.isComposing || e.keyCode === 229) return;
            if (e.key === "ArrowDown") { e.preventDefault(); setActive(rows.length ? (index + 1) % rows.length : 0); }
            else if (e.key === "ArrowUp") { e.preventDefault(); setActive(rows.length ? (index - 1 + rows.length) % rows.length : 0); }
            else if (e.key === "Enter") { e.preventDefault(); choose(index); }
          }}
        />
        <ul id="w8-palette-list" role="listbox" className="w8-palette-list">
          {rows.map((r, i) => (
            <li key={r.id} id={`w8-cmd-${r.id}`} role="option" aria-selected={i === index} className={i === index ? "w8-palette-item is-active" : "w8-palette-item"} onMouseEnter={() => setActive(i)} onClick={() => choose(i)}>
              <span dir="auto">{r.label}</span>
            </li>
          ))}
        </ul>
        {rows.length === 0 && <p className="muted-text" role="status">{t("w8PaletteEmpty")}</p>}
        <p className="muted-text small">{t("w8PaletteHint")}</p>
      </div>
    </div>
  );
}
