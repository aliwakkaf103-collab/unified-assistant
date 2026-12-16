import React from "react";
import { WakingHint } from "./WakingHint";
import { useFocusTrap } from "./focus";
import { useI18n } from "../i18n/I18nContext";

export function Button({
  variant = "primary",
  children,
  onClick,
  disabled,
  ...rest
}: React.ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "secondary" | "danger" }) {
  // An async onClick keeps the button disabled until it settles, so a double
  // tap cannot fire the same mutation twice.
  const [pending, setPending] = React.useState(false);
  const lock = React.useRef(false);
  const mounted = React.useRef(true);
  React.useEffect(() => () => { mounted.current = false; }, []);
  const handleClick = onClick
    ? (e: React.MouseEvent<HTMLButtonElement>) => {
        if (lock.current) return;
        const result = onClick(e) as unknown;
        if (result && typeof (result as Promise<unknown>).then === "function") {
          lock.current = true;
          setPending(true);
          const done = () => {
            lock.current = false;
            if (mounted.current) setPending(false);
          };
          (result as Promise<unknown>).then(done, done);
        }
      }
    : undefined;
  return (
    <button type="button" className={`btn btn-${variant}`} {...rest} disabled={disabled || pending} aria-busy={pending || undefined} onClick={handleClick}>
      {children}
    </button>
  );
}

export function Card({ title, actions, children, className }: { title?: string; actions?: React.ReactNode; children: React.ReactNode; className?: string }) {
  return (
    <section className={className ? `card ${className}` : "card"}>
      {(title || actions) && (
        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", marginBottom: 12, gap: 8 }}>
          {title && <h3 style={{ margin: 0, fontSize: 16 }}>{title}</h3>}
          {actions}
        </div>
      )}
      {children}
    </section>
  );
}

/** CSS-only skeleton rows shown while a list loads. Announced once as busy, rows are decorative. */
export function SkeletonList({ rows = 4, label }: { rows?: number; label?: string }) {
  const { t } = useI18n();
  return (
    <>
      <div className="skeleton-list" role="status" aria-busy="true" aria-label={label || t("loadingData")}>
        {Array.from({ length: rows }, (_, i) => (
          <div key={i} className="skeleton-row" aria-hidden="true">
            <span className="skeleton-line skeleton-line-title" />
            <span className="skeleton-line skeleton-line-body" />
          </div>
        ))}
      </div>
      {/* A skeleton that stays up for 6 s usually means the free API is waking up. */}
      <WakingHint active />
    </>
  );
}

/** Empty list state: a short message plus an optional next-action button. */
export function EmptyState({
  message,
  hint,
  actionLabel,
  onAction,
  actionDisabled,
}: {
  message: string;
  hint?: string;
  actionLabel?: string;
  onAction?: () => void;
  actionDisabled?: boolean;
}) {
  return (
    <div className="empty-state" role="status">
      <p className="empty-state-title" dir="auto">{message}</p>
      {hint && <p className="empty-state-hint muted-text" dir="auto">{hint}</p>}
      {actionLabel && onAction && (
        <Button variant="secondary" onClick={onAction} disabled={actionDisabled}>{actionLabel}</Button>
      )}
    </div>
  );
}

export function Badge({
  tone = "neutral",
  children,
}: {
  tone?: "neutral" | "success" | "warning" | "danger";
  children: React.ReactNode;
}) {
  const bgMap = {
    neutral: "var(--bg-elevated)",
    success: "var(--tint-success)",
    warning: "var(--tint-warning)",
    danger: "var(--tint-danger)",
  };
  return (
    <span
      style={{
        display: "inline-block",
        padding: "2px 8px",
        borderRadius: 999,
        fontSize: 12,
        fontWeight: 600,
        background: bgMap[tone],
        border: "1px solid var(--border-subtle)",
      }}
    >
      {children}
    </span>
  );
}

export function StateBanner({
  tone,
  message,
  onRetry,
  retryLabel,
  onDismiss,
  dismissLabel,
  id,
}: {
  tone: "error" | "success" | "info";
  message: string;
  onRetry?: () => void;
  retryLabel?: string;
  onDismiss?: () => void;
  dismissLabel?: string;
  id?: string;
}) {
  const { t } = useI18n();
  const colors = {
    error: "var(--tint-danger)",
    success: "var(--tint-success)",
    info: "var(--tint-info)",
  };
  return (
    <div
      id={id}
      role={tone === "error" ? "alert" : "status"}
      aria-live={tone === "error" ? "assertive" : "polite"}
      aria-atomic="true"
      style={{
        background: colors[tone],
        border: "1px solid var(--border-subtle)",
        padding: "10px 14px",
        borderRadius: "var(--radius-sm)",
        marginBottom: 16,
        display: "flex",
        justifyContent: "space-between",
        alignItems: "center",
        gap: 12,
      }}
    >
      <span>{message}</span>
      <span style={{ display: "inline-flex", alignItems: "center", gap: 8 }}>
        {onRetry && (
          <Button variant="secondary" onClick={onRetry}>
            {retryLabel || t("retry")}
          </Button>
        )}
        {onDismiss && (
          <button
            type="button"
            className="banner-dismiss"
            aria-label={dismissLabel || t("dismissBanner")}
            title={dismissLabel || t("dismissBanner")}
            onClick={onDismiss}
            style={{ background: "transparent", border: "none", cursor: "pointer", fontSize: 16, lineHeight: 1, padding: "6px 8px", color: "inherit" }}
          >
            ×
          </button>
        )}
      </span>
    </div>
  );
}

export function ConfirmDialog({
  open,
  title,
  message,
  confirmLabel,
  cancelLabel,
  onConfirm,
  onCancel,
}: {
  open: boolean;
  title: string;
  message: string;
  confirmLabel: string;
  cancelLabel: string;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const cardRef = React.useRef<HTMLDivElement>(null);
  // Escape cancels, Tab stays inside the dialog, focus starts on the safe
  // (cancel) button and returns to the opener afterwards.
  useFocusTrap(open, () => cardRef.current, onCancel, "button");
  if (!open) return null;
  return (
    <div className="modal-backdrop" role="dialog" aria-modal="true" aria-labelledby="confirm-title" aria-describedby="confirm-message">
      <div className="modal-card" ref={cardRef}>
        <h3 id="confirm-title" style={{ marginTop: 0 }}>{title}</h3>
        <p id="confirm-message" style={{ color: "var(--text-secondary)" }}>{message}</p>
        <div style={{ display: "flex", justifyContent: "flex-end", gap: 8, marginTop: 18 }}>
          <Button variant="secondary" onClick={onCancel}>{cancelLabel}</Button>
          <Button variant="danger" onClick={onConfirm}>{confirmLabel}</Button>
        </div>
      </div>
    </div>
  );
}

export function MiniBarChart({ items, formatValue }: { items: { label: string; value: number }[]; formatValue?: (value: number) => string }) {
  const maxVal = Math.max(1, ...items.map((i) => i.value));
  return (
    <div style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {items.map((item) => (
        <div key={item.label} role="img" aria-label={`${item.label}: ${formatValue ? formatValue(item.value) : item.value}`} style={{ display: "flex", alignItems: "center", gap: 10 }}>
          <span style={{ width: 110, fontSize: 13, color: "var(--text-secondary)" }} dir="auto">{item.label}</span>
          <div style={{ flex: 1, height: 12, background: "var(--bg-elevated)", borderRadius: 6, overflow: "hidden" }}>
            <div style={{ width: `${Math.round((item.value / maxVal) * 100)}%`, height: "100%", background: "var(--accent-primary)" }} />
          </div>
          <span style={{ width: 48, textAlign: "end", fontSize: 13, fontWeight: 600 }}>{formatValue ? formatValue(item.value) : item.value}</span>
        </div>
      ))}
    </div>
  );
}

export function SectionHeader({ title, subtitle }: { title: string; subtitle?: string }) {
  return (
    <div style={{ display: "grid", gap: 4, marginBottom: 12 }}>
      <h2 style={{ margin: 0, fontSize: 18 }}>{title}</h2>
      {subtitle && <p style={{ margin: 0, color: "var(--text-secondary)", fontSize: 13 }}>{subtitle}</p>}
    </div>
  );
}
