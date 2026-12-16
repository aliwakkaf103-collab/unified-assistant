import React, { useEffect, useState } from "react";
import { useI18n } from "../i18n/I18nContext";

/** The free API host sleeps when idle and can take up to a minute to wake. */
export const WAKING_HINT_DELAY_MS = 6000;

/** True once `active` has stayed true for `delayMs`. Resets as soon as `active` turns false. */
export function useSlowHint(active: boolean, delayMs: number = WAKING_HINT_DELAY_MS): boolean {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    if (!active) {
      setSlow(false);
      return undefined;
    }
    const id = window.setTimeout(() => setSlow(true), delayMs);
    return () => window.clearTimeout(id);
  }, [active, delayMs]);
  return slow;
}

/** Shows nothing for the first seconds, then a calm "waking up" line while `active` stays true. */
export function WakingHint({ active, delayMs }: { active: boolean; delayMs?: number }) {
  const { t } = useI18n();
  const slow = useSlowHint(active, delayMs);
  if (!active || !slow) return null;
  return (
    <p role="status" className="muted-text" data-testid="waking-hint" style={{ margin: "8px 0", textAlign: "center" }}>
      {t("wakingHint")}
    </p>
  );
}
