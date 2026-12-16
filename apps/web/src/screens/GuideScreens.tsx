/* P17: "شرح استخدام التطبيق" (usage guide) + "المساعدة والدعم" (help & support) screens.
 *
 * The guide renders the Arabic content JSON maintained in docs/app-guide (front 3):
 * searchable, collapsible sections, RTL dark, phone-first. Items marked "soon" carry
 * the same قريبًا badge as the rest of the app (p14 audit set).
 * The support screen reads SUPPORT_EMAIL / SUPPORT_WHATSAPP from the API (never
 * hardcoded in this public repo, the owner's rule 2026-12-05) and hides unset rows.
 */
import React, { useEffect, useMemo, useState } from "react";
import { apiFetch } from "../api/client";
import { useI18n } from "../i18n/I18nContext";
import guideData from "../guide/appGuideAr.json";

type GuideItem = { label: string; function: string; note?: string; status: string };
type GuideSection = { id: string; title: string; purpose: string | null; screen: string | null; source?: string; items: GuideItem[] };

const DATA = guideData as unknown as { title: string; updated: string; note: string; sections: GuideSection[] };

function matches(item: GuideItem, q: string): boolean {
  const hay = `${item.label} ${item.function} ${item.note || ""}`.toLowerCase();
  return hay.includes(q);
}

export function GuideScreen() {
  const { t } = useI18n();
  const [query, setQuery] = useState("");
  const q = query.trim().toLowerCase();
  const sections = useMemo(() => {
    if (!q) return DATA.sections;
    return DATA.sections
      .map((s) => ({
        ...s,
        items: s.items.filter(
          (item) => matches(item, q) || s.title.toLowerCase().includes(q) || (s.purpose || "").toLowerCase().includes(q),
        ),
      }))
      .filter((s) => s.items.length > 0);
  }, [q]);
  const total = sections.reduce((n, s) => n + s.items.length, 0);
  return (
    <div className="guide-screen">
      <p className="guide-note">{DATA.note}</p>
      <input
        type="search"
        className="guide-search"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
        placeholder={t("guideSearchPlaceholder")}
        aria-label={t("guideSearchPlaceholder")}
      />
      {total === 0 && <p className="guide-empty" role="status">{t("guideNoResults")}</p>}
      {sections.map((section, i) => (
        <details key={section.id} className="guide-section" open={q ? true : i === 0}>
          <summary className="guide-summary">
            <span className="guide-summary-title">{section.title}</span>
            <span className="guide-summary-count">{section.items.length}</span>
          </summary>
          {section.purpose && <p className="guide-purpose">{section.purpose}</p>}
          <ul className="guide-items">
            {section.items.map((item) => (
              <li key={item.label} className="guide-item">
                <div className="guide-item-head">
                  <strong className="guide-item-label">{item.label}</strong>
                  {item.status === "soon" && <span className="soon-badge">{t("soonBadge")}</span>}
                </div>
                <div className="guide-item-fn">{item.function}</div>
                {item.note && <div className="guide-item-note">{item.note}</div>}
              </li>
            ))}
          </ul>
        </details>
      ))}
    </div>
  );
}

type SupportContact = { email: string | null; whatsapp: string | null };

export function SupportScreen() {
  const { t } = useI18n();
  const [contact, setContact] = useState<SupportContact | null>(null);
  const [failed, setFailed] = useState(false);
  useEffect(() => {
    let live = true;
    apiFetch<SupportContact>("/support-contact")
      .then((data) => {
        if (live) setContact(data);
      })
      .catch(() => {
        if (live) setFailed(true);
      });
    return () => {
      live = false;
    };
  }, []);
  const email = contact?.email || null;
  const whatsappDigits = (contact?.whatsapp || "").replace(/[^0-9]/g, "");
  return (
    <div className="support-screen">
      <p className="support-intro">{t("supportIntro")}</p>
      {failed && <p className="support-empty" role="alert">{t("supportLoadError")}</p>}
      {!failed && contact && !email && !whatsappDigits && <p className="support-empty">{t("supportUnavailable")}</p>}
      {!failed && contact && (email || whatsappDigits) && (
        <ul className="support-list">
          {email && (
            <li>
              <a className="support-link" href={`mailto:${email}`}>
                <span className="support-link-label">{t("supportEmail")}</span>
                <span className="support-link-value" dir="ltr">{email}</span>
              </a>
            </li>
          )}
          {whatsappDigits && (
            <li>
              <a className="support-link" href={`https://wa.me/${whatsappDigits}`}>
                <span className="support-link-label">{t("supportWhatsapp")}</span>
                <span className="support-link-value" dir="ltr">{contact!.whatsapp}</span>
              </a>
            </li>
          )}
        </ul>
      )}
    </div>
  );
}
