import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Badge, Button } from "../../components/ui";
import { useI18n } from "../../i18n/I18nContext";
import { SOC_LABEL_KEYS } from "../../screens/SocSecurityScreen";

interface DetectionRule {
  id: string;
  rule_key: string;
  name: string;
  version: number;
  severity: string;
  mitre_tactic: string;
  mitre_technique: string;
  enabled: number | boolean;
}

const SEVERITIES = ["low", "medium", "high", "critical"] as const;

/** B09: detection rules editor - list existing rules and create new versioned
 * rules against POST /soc/rules. */
export function RulesEditorPanel() {
  const { t } = useI18n();
  const [rules, setRules] = useState<DetectionRule[]>([]);
  const [loaded, setLoaded] = useState(false);
  const [ruleKey, setRuleKey] = useState("");
  const [name, setName] = useState("");
  const [severity, setSeverity] = useState<(typeof SEVERITIES)[number]>("medium");
  const [mitreTactic, setMitreTactic] = useState("");
  const [condition, setCondition] = useState("{}");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const res = await apiFetch<{ items: DetectionRule[] }>("/soc/rules");
      setRules(res.items || []);
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoaded(true);
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const createRule = async () => {
    setError(null);
    let conditionJson: Record<string, unknown>;
    try {
      conditionJson = JSON.parse(condition || "{}");
    } catch {
      setError(t("ruleInvalidJson"));
      return;
    }
    setBusy(true);
    try {
      await apiFetch("/soc/rules", {
        method: "POST",
        body: JSON.stringify({
          rule_key: ruleKey.trim(),
          name: name.trim(),
          severity,
          mitre_tactic: mitreTactic.trim(),
          condition_json: conditionJson,
        }),
      });
      setRuleKey("");
      setName("");
      setMitreTactic("");
      setCondition("{}");
      await load();
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section aria-label={t("rulesEditor")}>
      <h3>
        {t("rulesEditor")} ({rules.length})
      </h3>
      {error ? <p role="alert">{error}</p> : null}
      {!error && loaded && rules.length === 0 ? <p>{t("rulesEmpty")}</p> : null}
      <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t("ruleKey")}</th>
            <th scope="col">{t("integrationName")}</th>
            <th scope="col">{t("ruleVersion")}</th>
            <th scope="col">{t("ruleSeverity")}</th>
            <th scope="col">{t("ruleMitre")}</th>
            <th scope="col">{t("emailLogStatus")}</th>
          </tr>
        </thead>
        <tbody>
          {rules.map((r) => (
            <tr key={r.id}>
              <td data-label={t("ruleKey")} dir="ltr">{r.rule_key}</td>
              <td data-label={t("integrationName")} dir="auto">{r.name}</td>
              <td data-label={t("ruleVersion")}>v{r.version}</td>
              <td data-label={t("ruleSeverity")}>
                <Badge>{SOC_LABEL_KEYS[r.severity] ? t(SOC_LABEL_KEYS[r.severity]) : r.severity}</Badge>
              </td>
              <td data-label={t("ruleMitre")}>
                {r.mitre_tactic} {r.mitre_technique}
              </td>
              <td data-label={t("emailLogStatus")}>{r.enabled ? t("ruleEnabled") : t("ruleDisabled")}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
      <fieldset>
        <legend>{t("ruleCreate")}</legend>
        <div style={{ display: "flex", gap: 8, flexWrap: "wrap" }}>
          <input aria-label={t("ruleKey")} placeholder={t("ruleKey")} value={ruleKey} onChange={(e) => setRuleKey(e.target.value)} />
          <input aria-label={t("integrationName")} placeholder={t("integrationName")} value={name} onChange={(e) => setName(e.target.value)} />
          <select aria-label={t("ruleSeverity")} value={severity} onChange={(e) => setSeverity(e.target.value as (typeof SEVERITIES)[number])}>
            {SEVERITIES.map((s) => (
              <option key={s} value={s}>
                {SOC_LABEL_KEYS[s] ? t(SOC_LABEL_KEYS[s]) : s}
              </option>
            ))}
          </select>
          <input aria-label={t("ruleMitreTactic")} placeholder={t("ruleMitreTactic")} value={mitreTactic} onChange={(e) => setMitreTactic(e.target.value)} />
          <input
            aria-label={t("ruleCondition")}
            placeholder='{"field": "..."}'
            value={condition}
            onChange={(e) => setCondition(e.target.value)}
          />
          <Button variant="secondary" disabled={busy || ruleKey.trim().length < 2 || name.trim().length < 2} onClick={() => void createRule()}>
            {t("ruleCreate")}
          </Button>
        </div>
      </fieldset>
    </section>
  );
}
