import React from "react";
import { useI18n } from "../i18n/I18nContext";

// Keyboard "skip to content" link. Hidden until focused (see .skip-link in global.css).
// The target element must carry id="main-content" and tabIndex={-1}.
export function SkipLink() {
  const { t } = useI18n();
  return (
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
  );
}
