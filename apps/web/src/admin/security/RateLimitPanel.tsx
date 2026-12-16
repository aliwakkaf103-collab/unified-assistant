import React, { useCallback, useEffect, useState } from "react";
import { apiFetch, friendlyError } from "../../api/client";
import { Button } from "../../components/ui";
import { useI18n } from "../../i18n/I18nContext";

/** B04: rate-limit hit panel over the runtime counter snapshot. */
export function RateLimitPanel() {
  const { t } = useI18n();
  const [counters, setCounters] = useState<Record<string, number>>({});
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const res = await apiFetch<{ counters: Record<string, number> }>("/metrics");
      setCounters(res.counters || {});
    } catch (err) {
      setError(friendlyError(err));
    } finally {
      setLoading(false);
    }
  }, [t]);

  useEffect(() => {
    void load();
  }, [load]);

  const rateLimitCounters = Object.entries(counters).filter(([name]) => name.includes("rate_limited"));
  const totalHits = rateLimitCounters.reduce((sum, [, v]) => sum + v, 0);

  return (
    <section aria-label={t("rateLimitPanel")}>
      <header style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
        <h3>
          {t("rateLimitPanel")} ({totalHits})
        </h3>
        <Button variant="secondary" disabled={loading} onClick={() => void load()}>
          {t("refresh")}
        </Button>
      </header>
      {error ? <p role="alert">{error}</p> : null}
      {!error && !rateLimitCounters.length ? <p>{t("rateLimitNone")}</p> : null}
      <div className="table-wrap">
      <table>
        <thead>
          <tr>
            <th scope="col">{t("rateLimitCounter")}</th>
            <th scope="col">{t("rateLimitHits")}</th>
          </tr>
        </thead>
        <tbody>
          {rateLimitCounters.map(([name, value]) => (
            <tr key={name}>
              <td data-label={t("rateLimitCounter")}>{name}</td>
              <td data-label={t("rateLimitHits")}>{value}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </div>
    </section>
  );
}
