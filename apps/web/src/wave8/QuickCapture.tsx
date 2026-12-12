import React, { useEffect, useRef, useState } from "react";
import { apiFetch, friendlyError, newIdempotencyKey } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import { useFocusTrap } from "../components/focus";
import { Button, StateBanner } from "../components/ui";

/** First line, trimmed, capped at 60 chars: becomes the memory subject. */
export function subjectFromText(text: string): string {
  const first = text.trim().split(/\r?\n/)[0].trim();
  return first.length > 60 ? first.slice(0, 57).trimEnd() + "..." : first;
}

export type CaptureOutcome = "saved" | "pending" | "rejected";
export function outcomeFromStatus(status: unknown): CaptureOutcome {
  return status === "active" ? "saved" : status === "rejected" ? "rejected" : "pending";
}

/** Alt+Shift+R toggles the box from any screen (Alt+Shift combinations never type a character). */
export function isCaptureKey(e: { key: string; altKey?: boolean; shiftKey?: boolean; ctrlKey?: boolean; metaKey?: boolean; code?: string }): boolean {
  return !!e.altKey && !!e.shiftKey && !e.ctrlKey && !e.metaKey && (e.code === "KeyR" || e.key.toLowerCase() === "r");
}

export function QuickCapture({ projectId, open, onOpenChange, onSaved, raised }: { projectId: string; open: boolean; raised?: boolean; onOpenChange: (v: boolean) => void; onSaved: () => void }) {
  const { t } = useI18n();
  const [text, setText] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<CaptureOutcome | null>(null);
  const cardRef = useRef<HTMLDivElement>(null);

  // B014: in a chat the fixed bubble must clear the composer, which auto-grows
  // with the draft (and can carry an attachments row above it). The static
  // 128px raise overlapped a tall composer, so lift the bubble to the
  // composer's measured top edge plus a margin, and never below the old 128px.
  const [composerLift, setComposerLift] = useState(0);
  useEffect(() => {
    if (!raised || typeof document === "undefined") return undefined;
    const composer = document.querySelector<HTMLElement>(".conv-composer");
    if (!composer) return undefined;
    const update = () => setComposerLift(Math.max(0, Math.round(window.innerHeight - composer.getBoundingClientRect().top)));
    update();
    let observer: ResizeObserver | null = null;
    if (typeof ResizeObserver !== "undefined") {
      observer = new ResizeObserver(update);
      observer.observe(composer);
    }
    window.addEventListener("resize", update);
    return () => {
      observer?.disconnect();
      window.removeEventListener("resize", update);
    };
  }, [raised]);
  const fabBottom = raised && composerLift > 0 ? Math.max(128, composerLift + 12) : null;

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (!isCaptureKey(e)) return;
      e.preventDefault();
      onOpenChange(!open);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, onOpenChange]);

  useEffect(() => {
    if (open) {
      setError(null);
      setNotice(null);
    }
  }, [open]);

  useFocusTrap(open, () => cardRef.current, () => onOpenChange(false), "textarea");

  async function save() {
    const content = text.trim();
    if (!content) return;
    setError(null);
    try {
      const saved = await apiFetch<{ status?: string }>("/memory/items", {
        method: "POST",
        headers: { "Idempotency-Key": newIdempotencyKey() },
        body: JSON.stringify({ ...(projectId ? { project_id: projectId } : {}), subject: subjectFromText(content), memory_type: "semantic", category: "fact", content, source: "quick_capture" }),
      });
      const outcome = outcomeFromStatus(saved?.status);
      setNotice(outcome);
      if (outcome !== "rejected") {
        setText("");
        onSaved();
      }
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  return (
    <>
      <button type="button" className={"w8-fab btn btn-secondary" + (raised ? " w8-fab-raised" : "")} style={fabBottom !== null ? { bottom: `${fabBottom}px` } : undefined} onClick={() => onOpenChange(true)} aria-haspopup="dialog">{t("w8CaptureButton")}</button>
      {open && (
        <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="w8-capture-title" onMouseDown={(e) => { if (e.target === e.currentTarget) onOpenChange(false); }}>
          <div className="modal-card" ref={cardRef}>
            <h3 id="w8-capture-title" style={{ marginTop: 0 }}>{t("w8CaptureTitle")}</h3>
            {error && <StateBanner tone="error" message={error} onRetry={() => void save()} retryLabel={t("retry")} />}
            {notice && <p role="status" className="muted-text">{notice === "saved" ? t("w8CaptureSaved") : notice === "pending" ? t("w8CapturePending") : t("w8CaptureRejected")}</p>}
            <label htmlFor="w8-capture-text" style={{ display: "block", marginBottom: 6 }}>{t("w8CaptureLabel")}</label>
            <textarea id="w8-capture-text" className="input" rows={4} maxLength={2000} dir="auto" value={text} placeholder={t("w8CapturePlaceholder")} onChange={(e) => setText(e.target.value)} />
            <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 14 }}>
              <Button variant="secondary" onClick={() => onOpenChange(false)}>{t("cancel")}</Button>
              <Button onClick={save} disabled={!text.trim()}>{t("w8CaptureSave")}</Button>
            </div>
          </div>
        </div>
      )}
    </>
  );
}
