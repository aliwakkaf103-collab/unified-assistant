import React, { useRef, useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import type { TranslationKey } from "../i18n/translations";
import { Button, Card, StateBanner } from "../components/ui";

export const MAX_CSV_CHARS = 200000;

export type ImportResult = { dry_run: boolean; total_rows: number; created: number; skipped_duplicates: number; rejected: { row: number; reason: string }[]; rejected_count: number };

const REASON_KEY: Record<string, TranslationKey> = {
  blank_name: "w8CiReasonBlankName",
  invalid_email: "w8CiReasonInvalidEmail",
  contact_limit: "w8CiReasonLimit",
};

export function reasonKey(reason: string): TranslationKey {
  return REASON_KEY[reason] || (reason.endsWith("_too_long") ? "w8CiReasonTooLong" : "w8CiReasonBlankName");
}

export function fillResult(template: string, r: Pick<ImportResult, "created" | "skipped_duplicates" | "rejected_count">): string {
  return template.replace("{created}", String(r.created)).replace("{skipped}", String(r.skipped_duplicates)).replace("{rejected}", String(r.rejected_count));
}

export function ContactsImport({ onDone }: { onDone?: () => void }) {
  const { t } = useI18n();
  const fileRef = useRef<HTMLInputElement | null>(null);
  const [text, setText] = useState("");
  const [result, setResult] = useState<ImportResult | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function run(dryRun: boolean) {
    if (!text.trim()) return;
    if (text.length > MAX_CSV_CHARS) { setError(t("w8CiTooBig")); return; }
    setError(null);
    try {
      const r = await apiFetch<ImportResult>("/contacts/import", { method: "POST", body: JSON.stringify({ csv_text: text, dry_run: dryRun }) });
      setResult(r);
      if (!dryRun) onDone?.();
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  async function pick(e: React.ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = "";
    if (!file) return;
    if (file.size > MAX_CSV_CHARS * 3) { setError(t("w8CiTooBig")); return; }
    setText(await file.text());
    setResult(null);
    setError(null);
  }

  return (
    <Card title={t("w8CiTitle")}>
      {error && <StateBanner tone="error" message={error} />}
      <p className="muted-text small" dir="auto">{t("w8CiHelp")}</p>
      <input ref={fileRef} className="sr-only" tabIndex={-1} type="file" accept=".csv,text/csv" aria-label={t("w8CiPick")} onChange={pick} />
      <Button variant="secondary" onClick={() => fileRef.current?.click()}>{t("w8CiPick")}</Button>
      <label htmlFor="w8-ci-text" style={{ display: "block", margin: "10px 0 6px" }}>{t("w8CiPaste")}</label>
      <textarea id="w8-ci-text" className="input" rows={5} dir="ltr" value={text} onChange={(e) => { setText(e.target.value); setResult(null); }} />
      <div style={{ display: "flex", gap: 8, marginTop: 10, flexWrap: "wrap" }}>
        <Button variant="secondary" disabled={!text.trim()} onClick={() => run(true)}>{t("w8CiCheck")}</Button>
        <Button disabled={!text.trim()} onClick={() => run(false)}>{t("w8CiImport")}</Button>
      </div>
      {result && (
        <div role="status" style={{ marginTop: 10 }} data-testid="ci-result">
          <p dir="auto">{fillResult(result.dry_run ? t("w8CiDryResult") : t("w8CiResult"), result)}</p>
          <ul className="small">
            {result.rejected.map((x) => (
              <li key={x.row} dir="auto">{t("w8CiRow").replace("{row}", String(x.row)).replace("{reason}", t(reasonKey(x.reason)))}</li>
            ))}
          </ul>
        </div>
      )}
    </Card>
  );
}
