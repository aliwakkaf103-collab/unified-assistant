import React, { useEffect } from "react";
import { reportError } from "../errorReporting";
import { ERROR_SCREEN_COPY } from "./errorScreenCopy";

type Lang = "ar" | "en";

/** Reads the saved language without the provider: these screens can render outside it (a crash, a bad path). */
export function savedLang(): Lang {
  try {
    return window.localStorage.getItem("ai_pref_lang") === "en" ? "en" : "ar";
  } catch {
    return "ar";
  }
}

function tr(lang: Lang, key: keyof typeof ERROR_SCREEN_COPY.ar): string {
  return ERROR_SCREEN_COPY[lang][key];
}

/** The static index.html title is Arabic; these screens set a title in their own language. */
export function frameTitle(title: string): string {
  return `${title} · Assistant`;
}

function Frame({ lang, testId, title, body, children }: { lang: Lang; testId: string; title: string; body: string; children: React.ReactNode }) {
  useEffect(() => {
    document.title = frameTitle(title);
  }, [title]);
  return (
    <main className="w8-fullpage" dir={lang === "ar" ? "rtl" : "ltr"} lang={lang} data-testid={testId}>
      <div className="w8-fullpage-card" role="alert">
        <h1 className="w8-fullpage-title">{title}</h1>
        <p className="w8-fullpage-body">{body}</p>
        <div className="w8-fullpage-actions">{children}</div>
      </div>
    </main>
  );
}

export function NotFoundScreen({ lang = savedLang() }: { lang?: Lang }) {
  return (
    <Frame lang={lang} testId="not-found" title={tr(lang, "w8NotFoundTitle")} body={tr(lang, "w8NotFoundBody")}>
      <a className="btn btn-primary" href="/">{tr(lang, "w8GoHome")}</a>
    </Frame>
  );
}

export function ErrorFallback({ lang = savedLang() }: { lang?: Lang }) {
  return (
    <Frame lang={lang} testId="error-boundary" title={tr(lang, "w8ErrorTitle")} body={tr(lang, "w8ErrorBody")}>
      <button type="button" className="btn btn-primary" onClick={() => window.location.reload()}>{tr(lang, "w8Reload")}</button>
      <a className="btn btn-secondary" href="/">{tr(lang, "w8GoHome")}</a>
    </Frame>
  );
}

/** Top-level boundary: a render crash shows a localised screen instead of a blank page. */
export class AppErrorBoundary extends React.Component<{ children: React.ReactNode }, { failed: boolean }> {
  state = { failed: false };

  static getDerivedStateFromError() {
    return { failed: true };
  }

  componentDidCatch(error: unknown) {
    // Name only: error messages can carry user data. Reported as name only through errorReporting (no message, no stack).
    console.error("A30 render error:", (error as { name?: string } | null)?.name || "Error");
    reportError("render", { name: (error as { name?: string } | null)?.name });
  }

  render() {
    return this.state.failed ? <ErrorFallback /> : this.props.children;
  }
}
