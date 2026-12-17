import { WakingHint } from "../components/WakingHint";
import { slugWithFallback, toWorkspaceSlug } from "./workspaceSlug";
import React, { useEffect, useRef, useState } from "react";
import { beginGoogleNonce, googleStartPath, takeGoogleNonce } from "./googleNonce";
import { apiFetch, ApiClientError, type AuthTokenSet } from "../api/client";
import { Button, Card, StateBanner } from "../components/ui";
import { SkipLink } from "../components/SkipLink";
import { LangToggleLabel } from "../components/LangToggleLabel";
import { useI18n } from "../i18n/I18nContext";
import { isGoogleAuthorizationUrl } from "./safeNav";
import { dismissRexPasswordSetup, getRexPasswordSetupState, subscribeRexPasswordSetup, peekRexPasswordSetupToken } from "./rexPasswordSetupHandoff";

const rexPrivatePilot = import.meta.env.VITE_REX_PRIVATE_PILOT === "1";

type AuthMode = "login" | "register" | "reset";

function readResetToken(): string {
  if (typeof window === "undefined") return "";
  const resetWindow = window as Window & { __A30_PASSWORD_RESET_TOKEN__?: string };
  const token = resetWindow.__A30_PASSWORD_RESET_TOKEN__ || "";
  delete resetWindow.__A30_PASSWORD_RESET_TOKEN__;
  return token;
}

type GoogleWindow = Window & { __A30_GOOGLE_TICKET__?: string; __A30_GOOGLE_ERROR__?: string };

/** The Android wrapper appends "A30AndroidApp/<version>" to the WebView user agent.
 * Google sign-in cannot complete inside the wrapper (the flow leaves the app and the
 * session lands in the system browser), so the button is hidden there (decision: v1). */
export function isAndroidAppWebView(): boolean {
  return typeof navigator !== "undefined" && navigator.userAgent.includes("A30AndroidApp");
}

export function AuthScreen({ onAuthenticated, sessionExpired = false }: { onAuthenticated: () => void; sessionExpired?: boolean }) {
  const { t, lang, setLang } = useI18n();
  const [resetToken, setResetToken] = useState(rexPrivatePilot ? "" : readResetToken);
  const [mode, setMode] = useState<AuthMode>(resetToken ? "reset" : !rexPrivatePilot && /^\/(register|signup)\/?$/.test(window.location.pathname) ? "register" : "login");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  // B017: show/hide toggle for the password fields - long generated passwords
  // on a phone keyboard are unverifiable without one.
  const [showPassword, setShowPassword] = useState(false);
  const [resetPassword, setResetPassword] = useState("");
  const [confirmResetPassword, setConfirmResetPassword] = useState("");
  const [displayName, setDisplayName] = useState("");
  const [tenantName, setTenantName] = useState("");
  const [tenantSlug, setTenantSlug] = useState("");
  const [inviteCode, setInviteCode] = useState(() => {
    try {
      return new URLSearchParams(window.location.search).get("invite") || "";
    } catch {
      return "";
    }
  });
  const [emailCode, setEmailCode] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [success, setSuccess] = useState<string | null>(null);
  const submitting = useRef(false);
  const [expiredDismissed, setExpiredDismissed] = useState(false);

  useEffect(() => {
    if (!rexPrivatePilot) return;
    function openSetup() {
      const state = getRexPasswordSetupState();
      if (state.kind === "none") return;
      const token = peekRexPasswordSetupToken();
      if (state.kind === "valid" && !token) return;
      setPassword("");
      setResetPassword("");
      setConfirmResetPassword("");
      setError(state.kind === "invalid" ? t("authResetTokenInvalid") : null);
      setSuccess(null);
      setExpiredDismissed(true);
      setResetToken(token);
      setMode(token ? "reset" : "login");
    }
    const unsubscribe = subscribeRexPasswordSetup(openSetup);
    openSetup();
    return unsubscribe;
  }, [t]);

  // Body flag for the stylesheet (replaces body:has(.login-card), unsupported before Chrome 105).
  useEffect(() => {
    document.body.classList.add("auth-screen");
    return () => document.body.classList.remove("auth-screen");
  }, []);

  useEffect(() => {
    const gw = window as GoogleWindow;
    const ticket = gw.__A30_GOOGLE_TICKET__;
    const gErr = gw.__A30_GOOGLE_ERROR__;
    delete gw.__A30_GOOGLE_TICKET__;
    delete gw.__A30_GOOGLE_ERROR__;
    if (gErr) {
      setError(
        gErr === "closed" || gErr === "locked"
          ? t("authRegistrationClosed")
          : gErr === "cancelled"
            ? t("authGoogleCancelled")
            : t("authGoogleFailed"),
      );
      return;
    }
    if (!ticket) return;
    setLoading(true);
    apiFetch<AuthTokenSet>("/auth/google/exchange", { method: "POST", body: JSON.stringify({ ticket, nonce: takeGoogleNonce() }) })
      .then(() => {
        onAuthenticated();
      })
      .catch(() => setError(t("authGoogleFailed")))
      .finally(() => setLoading(false));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  async function startGoogle() {
    setError(null);
    setSuccess(null);
    setLoading(true);
    try {
      const cn = await beginGoogleNonce();
      const res = await apiFetch<{ authorization_url: string }>(googleStartPath(cn));
      if (!isGoogleAuthorizationUrl(res.authorization_url)) throw new Error("unexpected authorization url");
      window.location.assign(res.authorization_url);
    } catch {
      setError(t("authGoogleFailed"));
      setLoading(false);
    }
  }

  async function sendRegistrationCode() {
    setError(null);
    setSuccess(null);
    if (!email.trim()) {
      setError(t("authEmailCodeNeedEmail"));
      return;
    }
    setLoading(true);
    try {
      await apiFetch("/auth/register/code", {
        method: "POST",
        body: JSON.stringify({ email: email.trim(), ...(inviteCode.trim() ? { invite_code: inviteCode.trim() } : {}) }),
      });
      setSuccess(t("authEmailCodeSent"));
    } catch (err) {
      setError(err instanceof ApiClientError ? err.message : t("offlineRetry"));
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    if (submitting.current) return;
    submitting.current = true;
    const revision = getRexPasswordSetupState().revision;
    const isCurrent = () => !rexPrivatePilot || getRexPasswordSetupState().revision === revision;
    setLoading(true);
    setError(null);
    setSuccess(null);
    try {
      if (mode === "login") {
        // The API sets the HttpOnly session cookies on this response; no
        // tokens are stored in the browser.
        await apiFetch<AuthTokenSet>("/auth/session", {
          method: "POST",
          body: JSON.stringify({ email, password }),
        });
        setPassword("");
        onAuthenticated();
      } else if (mode === "register") {
        const normalizedSlug = slugWithFallback(tenantSlug, tenantName);
        if (normalizedSlug.length < 2) {
          setError(t("authSlugInvalid"));
          return;
        }
        await apiFetch("/auth/register", {
          method: "POST",
          body: JSON.stringify({
            email,
            password,
            display_name: displayName,
            tenant_name: tenantName,
            tenant_slug: normalizedSlug,
            ...(inviteCode.trim() ? { invite_code: inviteCode.trim() } : {}),
            ...(emailCode.trim() ? { email_code: emailCode.trim() } : {}),
          }),
        });
        setSuccess(t("authRegisterDone"));
        setMode("login");
      } else if (resetToken) {
        if (resetPassword !== confirmResetPassword) {
          setError(t("authResetMismatch"));
          return;
        }
        await apiFetch("/auth/password-reset/confirm", {
          method: "POST",
          body: JSON.stringify({
            token: resetToken,
            password: resetPassword,
            password_confirmation: confirmResetPassword,
          }),
        });
        if (!isCurrent()) return;
        if (rexPrivatePilot) dismissRexPasswordSetup();
        setResetToken("");
        setResetPassword("");
        setConfirmResetPassword("");
        setSuccess(t("authResetDone"));
        setMode("login");
      } else {
        await apiFetch("/auth/password-reset/request", {
          method: "POST",
          body: JSON.stringify({ email }),
        });
        setSuccess(t("authResetSent"));
      }
    } catch (err) {
      if (!isCurrent()) return;
      if (err instanceof ApiClientError) {
        setError(
          err.code === "ACCESS_LOCKED"
            ? t("authAccountLocked")
            : err.code === "EMAIL_VERIFICATION_REQUIRED"
              ? t("authEmailCodeInvalid")
              : err.code === "REGISTRATION_CLOSED"
              ? t("authRegistrationClosed")
              : mode === "reset" && err.code === "SERVICE_UNAVAILABLE"
                ? t("authResetUnavailable")
                : mode === "reset" && err.code === "INVALID_RESET_TOKEN"
                  ? t("authResetTokenInvalid")
                  : err.message,
        );
      } else {
        setError(t("offlineRetry"));
      }
    } finally {
      submitting.current = false;
      setLoading(false);
    }
  }

  // Localized HTML5 validation: native bubbles follow the browser UI locale, so an
  // English browser shows English messages on the Arabic UI (found in the 2026-12-04
  // live Arabic UX audit). Replace them with app-locale messages; clear on input so
  // the field can become valid again.
  function validityMessage(v: ValidityState): string {
    if (v.valueMissing) return t("fieldRequired");
    if (v.typeMismatch) return t("fieldEmailInvalid");
    if (v.tooShort) return t("fieldTooShort");
    if (v.patternMismatch) return t("fieldPatternInvalid");
    return "";
  }

  function handleInvalid(e: React.FormEvent<HTMLInputElement>) {
    const msg = validityMessage(e.currentTarget.validity);
    if (msg) e.currentTarget.setCustomValidity(msg);
  }

  function clearCustomValidity(e: React.FormEvent<HTMLInputElement>) {
    e.currentTarget.setCustomValidity("");
  }

  // b7: in register the email sits above "send code" so it is typed before the button is pressed.
  const emailField = (
      <label htmlFor="auth-email">
        <span>{t("email")}</span>
        <input id="auth-email" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" type="email" name="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
      </label>
  );

  return (
    <main id="main-content" tabIndex={-1} className="main-content" style={{ minHeight: "calc(var(--vh, 1vh) * 100)", display: "flex", alignItems: "center", justifyContent: "center", padding: 24 }}>
      <SkipLink />
      <div style={{ width: "100%", maxWidth: 440 }}>
        <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 12 }}>
          <Button variant="secondary" onClick={() => setLang(lang === "ar" ? "en" : "ar")}>
            <LangToggleLabel current={lang === "ar" ? "ar" : "en"} />
          </Button>
        </div>
        <Card className="login-card">
          {/* The page's only h1 (the shared Card title would be an h3). Same look as Card's title row. */}
          {rexPrivatePilot ? (
            <header className="rex-auth-intro">
              <h1>{lang === "ar" ? "ريكس" : "Rex"}</h1>
              <p>{lang === "ar" ? "مساعد محادثة تجريبي. اسأله بالعربي أو جرّب معه فكرة أو نص." : "An early chat assistant. Ask a question, explore an idea, or work on a draft."}</p>
              <h2>{mode === "reset" ? t("authResetTitle") : t("authLoginTitle")}</h2>
              {mode === "login" && <p className="rex-auth-access">{lang === "ar" ? "الدخول للحسابات المفعّلة بس. التسجيل العام مقفّل." : "Sign-in is for activated accounts only. Public signup is closed."}</p>}
            </header>
          ) : (
            <h1 style={{ margin: "0 0 12px", fontSize: 16 }}>{mode === "login" ? t("authLoginTitle") : mode === "register" ? t("authRegisterTitle") : t("authResetTitle")}</h1>
          )}
          {sessionExpired && !expiredDismissed && !error && !success && <StateBanner tone="info" message={t("sessionExpiredBanner")} id="auth-session-expired" />}
          {error && <StateBanner tone="error" message={error} id="auth-error" />}
          {success && <StateBanner tone="success" message={success} id="auth-success" />}
          <WakingHint active={loading} />

          <form onSubmit={handleSubmit} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
            {mode === "reset" ? (
              <>
                <p style={{ color: "var(--text-secondary)" }}>{resetToken ? t("authResetChoosePassword") : t("authResetNotice")}</p>
                {!resetToken && (
                  <label htmlFor="auth-reset-email">
                    <span>{t("email")}</span>
                    <input id="auth-reset-email" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" type="email" name="email" autoComplete="email" required value={email} onChange={(e) => setEmail(e.target.value)} />
                  </label>
                )}
                {resetToken && (
                  <>
                    <label htmlFor="auth-reset-password">
                      <span>{t("authResetPassword")}</span>
                      <input id="auth-reset-password" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={resetPassword} onChange={(e) => setResetPassword(e.target.value)} />
                    </label>
                    <label htmlFor="auth-reset-confirm">
                      <span>{t("authResetConfirmPassword")}</span>
                      <input id="auth-reset-confirm" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" type="password" required minLength={8} maxLength={128} autoComplete="new-password" value={confirmResetPassword} onChange={(e) => setConfirmResetPassword(e.target.value)} />
                    </label>
                  </>
                )}
                <Button type="submit" disabled={loading}>
                  {resetToken ? t("authResetSubmit") : t("authResetRequest")}
                </Button>
              </>
            ) : (
              <>
                {mode === "register" && (
                  <>
                    <label htmlFor="auth-name">
                      <span>{t("displayName")}</span>
                      <input id="auth-name" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" name="name" autoComplete="name" required value={displayName} onChange={(e) => setDisplayName(e.target.value)} />
                    </label>
                    <label htmlFor="auth-organization">
                      <span>{t("workspaceName")}</span>
                      <input id="auth-organization" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" name="organization" autoComplete="organization" required value={tenantName} onChange={(e) => { setTenantName(e.target.value); setTenantSlug(toWorkspaceSlug(e.target.value)); }} />
                    </label>
                    <label htmlFor="auth-slug">
                      <span>{t("workspaceSlug")}</span>
                      <input id="auth-slug" aria-describedby={error ? "auth-error auth-slug-hint" : "auth-slug-hint"} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" required minLength={2} maxLength={64} pattern="[a-z0-9]+(?:-[a-z0-9]+)*" value={tenantSlug} onChange={(e) => setTenantSlug(toWorkspaceSlug(e.target.value))} />
                    </label>
                    <small id="auth-slug-hint" className="muted-text" dir="auto">{t("authSlugHint")}</small>
                    <label htmlFor="auth-invite">
                      <span>{t("authInviteCode")}</span>
                      <input id="auth-invite" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" value={inviteCode} onChange={(e) => setInviteCode(e.target.value)} placeholder={t("authInviteCodeHint")} />
                    </label>
                    {emailField}
                    {(
                      <>
                        <Button type="button" disabled={loading} onClick={sendRegistrationCode}>
                          {t("authSendEmailCode")}
                        </Button>
                        <label htmlFor="auth-email-code">
                          <span>{t("authEmailCode")}</span>
                          <input id="auth-email-code" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" name="one-time-code" autoComplete="one-time-code" inputMode="numeric" pattern="[0-9]{6}" maxLength={6} required value={emailCode} onChange={(e) => setEmailCode(e.target.value.replace(/[^0-9]/g, ""))} placeholder="123456" />
                        </label>
                      </>
                    )}
                  </>
                )}
                {mode !== "register" && emailField}
                <label htmlFor="auth-password">
                  <span>{t("password")}</span>
                  <span className="password-row">
                    <input id="auth-password" aria-describedby={error ? "auth-error" : undefined} aria-invalid={error ? true : undefined} onInvalid={handleInvalid} onInput={clearCustomValidity} className="input" dir="ltr" type={showPassword ? "text" : "password"} name="password" autoComplete={mode === "register" ? "new-password" : "current-password"} required minLength={8} value={password} onChange={(e) => setPassword(e.target.value)} />
                    <button type="button" className="btn btn-secondary password-toggle" aria-pressed={showPassword} onClick={() => setShowPassword((v) => !v)}>
                      {t(showPassword ? "hidePassword" : "showPassword")}
                    </button>
                  </span>
                </label>
                <Button type="submit" disabled={loading}>
                  {mode === "login" ? t("signIn") : t("register")}
                </Button>
              </>
            )}
          </form>

          {!rexPrivatePilot && mode !== "reset" && !isAndroidAppWebView() && (
            <div style={{ marginTop: 14 }}>
              <Button type="button" variant="secondary" disabled={loading} onClick={startGoogle} data-testid="google-signin">
                {mode === "login" ? t("authGoogleSignIn") : t("authGoogleSignUp")}
              </Button>
            </div>
          )}

          {(!rexPrivatePilot || mode === "reset") && <div style={{ display: "flex", justifyContent: "space-between", marginTop: 14, fontSize: 13 }}>
            <button type="button" className="nav-item" style={{ width: "auto", padding: 4 }} onClick={() => { if (rexPrivatePilot) { dismissRexPasswordSetup(); setResetToken(""); setResetPassword(""); setConfirmResetPassword(""); } setError(null); setSuccess(null); setExpiredDismissed(true); setMode(mode === "login" ? "register" : "login"); }}>
              {mode === "login" ? t("authRegisterTitle") : t("authLoginTitle")}
            </button>
            {!rexPrivatePilot && mode !== "reset" && (
              <button type="button" className="nav-item" style={{ width: "auto", padding: 4 }} onClick={() => { setError(null); setSuccess(null); setExpiredDismissed(true); setMode("reset"); }}>
                {t("authResetTitle")}
              </button>
            )}
          </div>}
        </Card>
      </div>
    </main>
  );
}
