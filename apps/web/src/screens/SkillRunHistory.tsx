/** P17: per-skill run history. Self-contained toggle + lazy-loaded list; the
 * skills row only renders <SkillRunHistory skillId={id} /> (one line). */
import React, { useState } from "react";
import { apiFetch, friendlyError } from "../api/client";
import { Badge, Button } from "../components/ui";
import { formatDateTime } from "../i18n/formatTime";
import { useI18n } from "../i18n/I18nContext";
import { statusLabel } from "../i18n/statusLabel";

export type SkillRun = {
  id: string;
  status: string;
  version?: string;
  duration_ms?: number;
  cost_usd?: number;
  error_detail?: string | null;
  created_at: string;
};

export function SkillRunHistory({ skillId }: { skillId: string }) {
  const { t, lang } = useI18n();
  const [open, setOpen] = useState(false);
  const [runs, setRuns] = useState<SkillRun[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  async function toggle() {
    if (open) {
      setOpen(false);
      return;
    }
    setOpen(true);
    if (runs !== null) return;
    try {
      const res = await apiFetch<{ items: SkillRun[] }>(`/skills/${skillId}/runs`);
      setRuns(res.items || []);
    } catch (err) {
      setError(friendlyError(err));
    }
  }

  return (
    <span className="skill-history">
      <Button variant="secondary" aria-expanded={open} onClick={() => void toggle()}>{t("skillRunHistory")}</Button>
      {open && (
        <div className="skill-history-panel" role="region" aria-label={t("skillRunHistory")}>
          {error && <p className="muted-text">{error}</p>}
          {!error && runs === null && <p className="muted-text" role="status">{t("loadingData")}</p>}
          {runs !== null && runs.length === 0 && !error && <p className="muted-text">{t("skillRunsEmpty")}</p>}
          {(runs || []).map((r) => (
            <p key={String(r.id)} className="skill-history-row">
              <Badge>{statusLabel(t, String(r.status))}</Badge>{" "}
              <span dir="auto">{formatDateTime(r.created_at, lang)}</span>
              {r.duration_ms ? <span className="muted-text"> · {Math.round(Number(r.duration_ms) / 1000)}s</span> : null}
              {r.error_detail ? <span className="muted-text"> · {String(r.error_detail).slice(0, 120)}</span> : null}
            </p>
          ))}
        </div>
      )}
    </span>
  );
}
