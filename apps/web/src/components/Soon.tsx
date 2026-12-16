import React from "react";
import { useI18n } from "../i18n/I18nContext";

/**
 * "قريبًا / Soon" marker (the owner's ask, 2026-12-05): a feature that is not functional end
 * to end stays visible, greyed, with a small badge, and does nothing on tap. The badge
 * follows the active theme through surface tokens. The wrapped control must ALSO be
 * disabled at its source (disabled attribute) so keyboard users cannot reach it;
 * .soon-dim only covers pointer input.
 */
export function SoonTag() {
  const { t } = useI18n();
  return <span className="soon-badge">{t("soonBadge")}</span>;
}

export function Soon({ children }: { children: React.ReactNode }) {
  return (
    <span className="soon-wrap" aria-disabled="true">
      <span className="soon-dim">{children}</span>
      <SoonTag />
    </span>
  );
}
