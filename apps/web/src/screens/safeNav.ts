// Defense in depth: only navigate to the Google consent screen when the API hands back a plain https
// accounts.google.com URL. A compromised or misconfigured API response must not be able to send the
// browser to another host or to a javascript:/data: URL.
export function isGoogleAuthorizationUrl(raw: unknown): raw is string {
  if (typeof raw !== "string" || raw.length === 0 || raw.length > 4096) return false;
  try {
    const u = new URL(raw);
    return u.protocol === "https:" && u.hostname === "accounts.google.com" && !u.username && !u.password;
  } catch {
    return false;
  }
}
