import React, { useState } from "react";
import { Button } from "../components/ui";
import { useI18n } from "../i18n/I18nContext";

/** Split "a, b،c" into trimmed, non-empty, de-duplicated tags (Latin and Arabic commas). The server normalizes the rest. */
export function parseTagInput(text: string): string[] {
  const out: string[] = [];
  for (const part of text.split(/[,،]/)) {
    const tag = part.trim();
    if (tag && !out.some((x) => x.toLowerCase() === tag.toLowerCase())) out.push(tag);
  }
  return out;
}

export function TagChips({ tags }: { tags: string[] }) {
  const { t } = useI18n();
  if (tags.length === 0) return <span className="muted-text">{t("contactsNoTags")}</span>;
  return (
    <span className="tag-chips">
      {tags.map((tag) => (
        <span key={tag} className="tag-chip" dir="auto">{tag}</span>
      ))}
    </span>
  );
}

/** Inline editor: comma-separated input + save. onSave rejects to keep the editor open (caller shows the error). */
export function TagEditor({
  initial,
  onSave,
  onCancel,
  idPrefix,
}: {
  initial: string[];
  onSave: (tags: string[]) => Promise<void>;
  onCancel: () => void;
  idPrefix: string;
}) {
  const { t } = useI18n();
  const [text, setText] = useState(initial.join(", "));
  return (
    <form
      className="tag-editor"
      onSubmit={(e) => {
        e.preventDefault();
        void onSave(parseTagInput(text)).catch(() => undefined);
      }}
    >
      <input id={`${idPrefix}-tags`} className="input" dir="auto" aria-label={t("contactsTagsInput")} placeholder={t("contactsTagsInput")} value={text} onChange={(e) => setText(e.target.value)} />
      <Button type="submit">{t("contactsSaveTags")}</Button>
      <Button type="button" variant="secondary" onClick={onCancel}>{t("tagsCancel")}</Button>
    </form>
  );
}
