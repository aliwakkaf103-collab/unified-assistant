import React from "react";
import { getDictionary } from "../i18n/dictionaries";
import { useI18n } from "../i18n/I18nContext";
import { CHANGELOG, sortedChangelog } from "./changelog";

/** P33: static "what's new" list, newest release first (AR/EN). */
export function SubscriberChangelog() {
  const { lang } = useI18n();
  const entries = sortedChangelog(CHANGELOG);
  return (
    <div data-testid="changelog">
      {entries.map((e) => (
        <article key={e.id} style={{ marginBottom: 12 }}>
          <h4 style={{ margin: "0 0 4px" }}>
            <span dir="ltr">{e.date}</span> · {e.title[lang]}
          </h4>
          <ul style={{ margin: 0, paddingInlineStart: 20 }}>
            {e.items.map((it, i) => (
              <li key={i}>{it[lang]}</li>
            ))}
          </ul>
        </article>
      ))}
    </div>
  );
}

export function changelogTitle(lang: "ar" | "en"): string {
  return getDictionary(lang)?.subChangelogTitle ?? "";
}
