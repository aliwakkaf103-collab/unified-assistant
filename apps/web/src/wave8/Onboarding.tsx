import React, { useEffect, useState } from "react";
import { apiFetch } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import type { TranslationKey } from "../i18n/translations";
import type { ScreenId } from "../components/chrome";
import { Button, Card } from "../components/ui";

export type OnboardingStep = { key: string; done: boolean };
type Status = { steps: OnboardingStep[]; done: number; total: number; complete: boolean };

const STEP_LABEL: Record<string, TranslationKey> = { chat: "w8OnbChat", memory: "w8OnbMemory", document: "w8OnbDocument", task: "w8OnbTask" };
const STEP_SCREEN: Record<string, ScreenId> = { chat: "conversations", memory: "memory", document: "knowledge", task: "tasks" };

export const dismissKey = (userId: string) => `a30_onboarding_dismissed:${userId}`;

export function isDismissed(userId: string, storage: Pick<Storage, "getItem"> = window.localStorage): boolean {
  try {
    return storage.getItem(dismissKey(userId)) === "1";
  } catch {
    return false;
  }
}

/** Pure view of the checklist so it can be tested without a network. */
export function OnboardingView({ status, onGo, onDismiss }: { status: Status; onGo: (screen: ScreenId) => void; onDismiss: () => void }) {
  const { t } = useI18n();
  const steps = Array.isArray(status.steps) ? status.steps : [];
  const progress = t("w8OnbProgress").replace("{done}", String(Number(status.done) || 0)).replace("{total}", String(Number(status.total) || steps.length));
  return (
    <Card title={t("w8OnbTitle")} className="w8-onboarding" actions={<Button variant="secondary" onClick={onDismiss}>{t("w8OnbDismiss")}</Button>}>
      <p className="muted-text" role="status" data-testid="onb-progress">{status.complete ? t("w8OnbComplete") : progress}</p>
      <ul className="w8-onb-list">
        {steps.map((s) => (
          <li key={s.key} className={s.done ? "w8-onb-step is-done" : "w8-onb-step"}>
            <span aria-hidden="true" className="w8-onb-mark">{s.done ? "✓" : "○"}</span>
            <span dir="auto" style={{ flex: 1 }}>{STEP_LABEL[s.key] ? t(STEP_LABEL[s.key]) : s.key}</span>
            {!s.done && STEP_SCREEN[s.key] && <Button variant="secondary" onClick={() => onGo(STEP_SCREEN[s.key])}>{t("w8OnbOpen")}</Button>}
          </li>
        ))}
      </ul>
    </Card>
  );
}

export function Onboarding({ userId, onGo }: { userId: string; onGo: (screen: ScreenId) => void }) {
  const [status, setStatus] = useState<Status | null>(null);
  const [hidden, setHidden] = useState(() => !userId || isDismissed(userId));

  useEffect(() => {
    if (hidden) return undefined;
    let alive = true;
    apiFetch<Status>("/onboarding").then((s) => { if (alive) setStatus(s); }, () => undefined); // a failed check just hides the card
    return () => { alive = false; };
  }, [hidden]);

  if (hidden || !status) return null;
  return (
    <OnboardingView
      status={status}
      onGo={onGo}
      onDismiss={() => {
        try { window.localStorage.setItem(dismissKey(userId), "1"); } catch { /* storage blocked: hidden for this visit only */ }
        setHidden(true);
      }}
    />
  );
}
